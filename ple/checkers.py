"""Checkers the harness runs: a script the model registers for one deliverable tests every new version.

The model writes a checker for its design (clash-free routes, every load served, any gate the instruction
sets) and registers it with the `checker` tool. From then on the harness runs `python3 SCRIPT FILE` in the task
container on each candidate the issue desk is offered for that deliverable, and on the version on disk, so the
desk keeps the version that passes more of its checks, then the one with the smaller total violation. Before
the model finishes, the checker runs on the issued file and what it finds failing is reported. The script runs
in the task container, never in the harness's process, always on a copy of the file beside it, with a timeout
that leaves the final summary its time; each version is run once. A checker that crashes or prints no result
line is skipped for that version, and one that hangs is not run again until the script changes: the desk ranks
by its other criteria.
"""

import hashlib
import json
import math
import posixpath
import secrets
import shlex
import sys
import time
import weakref
from dataclasses import dataclass, field, replace
from typing import Any

import taskbridge
from ple import trace
from ple.container import TEMP_MARK, probe
from ple.switches import enabled

TIMEOUT_SEC = 60
KEEP_SEC = 200  # time left that no checker run may reach into: the loop's final summary needs it
OUTPUT_CHARS = 4_000
DETAIL_LINES = 8
SYSTEM_LINE = (
    "- checker: register a Python script that tests one deliverable. The harness runs `python3 SCRIPT FILE` on"
    " every new version of it, keeps the version that passes more checks, and runs it on the issued file"
    ' before you finish. Its last line of output must be a JSON object: {"passed": n, "failed": n,'
    ' "violation": total amount by which the failing checks miss}.'
)
SPEC = {
    "type": "function",
    "function": {
        "name": "checker",
        "description": (
            "Register a Python script that tests one graded deliverable: the harness runs `python3 SCRIPT FILE`"
            " on each new version, keeps the version that passes more checks, and runs it before you finish."
            ' Its last output line must be JSON: {"passed": n, "failed": n, "violation": x}.'
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "script": {"type": "string", "description": "Path of the checker script in the work folder."},
                "deliverable": {"type": "string", "description": "The graded path it tests."},
            },
            "required": ["script", "deliverable"],
        },
    },
}
SAMPLES = {
    "compliant": "A sample of the deliverable that meets every check; the checker must pass it.",
    "violating": "A sample that breaks at least one check; the checker must fail it.",
}
SELF_TEST = (
    " Before the checker is used it runs on two samples you write: one that meets every check (compliant) and one"
    " that breaks at least one (violating)."
)


def _spec() -> dict:
    if not enabled("checkertest"):
        return SPEC
    fn = SPEC["function"]
    props = {**fn["parameters"]["properties"], **{k: {"type": "string", "description": d} for k, d in SAMPLES.items()}}
    params = {**fn["parameters"], "properties": props, "required": ["script", "deliverable", *SAMPLES]}
    return {**SPEC, "function": {**fn, "description": fn["description"] + SELF_TEST, "parameters": params}}


OBJECTIVE = (
    ' When the task has an objective, add "objective": <its value> and "sense": "min" or "max"; a version that'
    " ties on the checks ranks higher when its objective is better."
)


@dataclass(frozen=True)
class Result:
    passed: int
    failed: int
    violation: float | None
    detail: str  # the lines the script printed before its result
    objective: float | None = None  # higher is better: a stated objective, negated when it is minimized


@dataclass
class _State:
    scripts: dict[str, str] = field(default_factory=dict)  # deliverable -> script
    seen: dict[tuple, Result | None] = field(default_factory=dict)  # (script stamp, version) -> result
    hung: set[tuple] = field(default_factory=set)  # script stamps that ran out of time


_states: "weakref.WeakKeyDictionary[Any, _State]" = weakref.WeakKeyDictionary()


def tool_specs(session) -> list[dict]:
    return [_spec()] if enabled("checker") else []


def _path(session, path: str) -> str:
    path = str(path or "").strip()
    return posixpath.normpath(path if path.startswith("/") else posixpath.join(session.workdir, path))


async def call(session, args: dict) -> str:
    """Registers a checker for a graded deliverable; an error line when either path will not do."""
    from ple import guard  # here: the guard imports the records, which offer this tool

    state = guard.state_for(session)
    script, deliverable = _path(session, args.get("script")), _path(session, args.get("deliverable"))
    if state is None or not state.manifest.covers(deliverable):
        return f"error: {deliverable} is not a graded path; a checker tests one deliverable the instruction names"
    if (await probe(session, script)).kind != "file":
        return f"error: there is no file at {script}; write the checker first"
    tested = ""
    if enabled("checkertest"):
        tested = await _self_test(session, script, deliverable, args)
        if tested.startswith("error: "):
            trace.note(session, "selftest", f"{posixpath.basename(script)} failed")
            return tested
    _states.setdefault(session, _State()).scripts[deliverable] = script
    trace.note(session, "checker", f"{posixpath.basename(script)} for {posixpath.basename(deliverable)}")
    return (
        f"Registered {script} for {deliverable}. The harness runs `python3 {script} FILE` on each new version of"
        f" {deliverable} and keeps the one that passes more checks, and runs it on the issued file before you"
        ' finish. Its last output line must be one JSON object: {"passed": <checks passed>, "failed": <checks'
        ' failed>, "violation": <total amount by which the failing checks miss>}.'
        + (OBJECTIVE if enabled("objective") else "")
        + tested
    )


async def _self_test(session, script: str, deliverable: str, args: dict) -> str:
    """Runs the checker on the compliant and the violating sample: a line for the registration reply when it
    passes the first and fails the second, else an error line saying what to fix."""
    paths = {key: _path(session, args.get(key)) if args.get(key) else "" for key in SAMPLES}
    if not all(paths.values()):
        return (
            "error: give compliant and violating: a sample of the deliverable that meets every check and one that"
            " breaks at least one; the checker must pass the first and fail the second before it is used"
        )
    state = _states.setdefault(session, _State())
    stamp = await _stamp(session, state, script)
    if stamp is None:
        return f"error: {script} cannot be run (it hung or is gone)"
    found = {}
    for key, path in paths.items():
        try:
            data = await session.read_file(path)
        except taskbridge.Cancelled:
            raise
        except Exception:  # noqa: BLE001 - a sample that cannot be read is the model's to fix
            return f"error: cannot read the {key} sample {path}"
        found[key] = await _cached(session, state, stamp, deliverable, data)
    good, bad = found["compliant"], found["violating"]
    if good is None or bad is None:
        return f"error: {script} gave no result line on a sample; its last output line must be the JSON result"
    if good.failed or not good.passed:
        failing = f"{good.failed} of {good.passed + good.failed} checks failing: {good.detail or 'no detail'}"
        return f"error: {script} fails the compliant sample ({failing}); fix the checker or the sample"
    if not bad.failed:
        return (
            f"error: {script} passes the violating sample ({bad.passed} of {bad.passed} checks); a check that"
            " cannot fail is not a check: fix the checker or the sample"
        )
    return (
        f" Self-test: passes the compliant sample ({good.passed} of {good.passed}) and fails the violating one"
        f" ({bad.failed} of {bad.passed + bad.failed} failing)."
    )


def _parse(output: str) -> Result | None:
    lines = [line.strip() for line in output.splitlines() if line.strip()]
    for k in range(len(lines) - 1, -1, -1):
        try:
            found = json.loads(lines[k])
        except ValueError:
            continue
        passed, failed = (found.get(key) if isinstance(found, dict) else None for key in ("passed", "failed"))
        if not all(isinstance(n, int) and not isinstance(n, bool) and n >= 0 for n in (passed, failed)):
            continue
        violation = found.get("violation")
        ok = isinstance(violation, int | float) and not isinstance(violation, bool) and violation >= 0
        detail = "; ".join(lines[max(0, k - DETAIL_LINES) : k])[:400]
        objective, sense = found.get("objective"), str(found.get("sense") or "min").lower()
        number = isinstance(objective, int | float) and not isinstance(objective, bool) and math.isfinite(objective)
        signed = (-1.0 if sense.startswith("min") else 1.0) * float(objective) if number else None
        return Result(passed, failed, float(violation) if ok else None, detail, signed)
    return None


def _box(session) -> float | None:
    """How long a checker run may take now; None when it would reach into the final summary's time."""
    left = session.time_left()
    if left is None:
        return TIMEOUT_SEC
    room = left - KEEP_SEC
    return min(TIMEOUT_SEC, room) if room >= 5 else None


async def _stamp(session, state: _State, script: str) -> tuple | None:
    """The script's identity as it is now; None when it is gone or has hung in this form."""
    code = await probe(session, script)
    stamp = (script, code.size, code.mtime)
    return stamp if code.kind == "file" and stamp not in state.hung else None


def _copy_of(path: str) -> str:
    stem, ext = posixpath.splitext(posixpath.basename(path))
    return posixpath.join(posixpath.dirname(path), f".{stem}{TEMP_MARK}chk{secrets.token_hex(3)}{ext}")


async def _run(session, state: _State, stamp: tuple, path: str, data: bytes | None) -> Result | None:
    """The checker's result on a copy of a version of `path`: `data`, or the file on disk when it is None. The
    copy is removed after the run."""
    box = _box(session)
    if box is None:
        return None
    script, copy = stamp[0], _copy_of(path)
    q = shlex.quote(copy)
    fill = "" if data is not None else f"cp -p {shlex.quote(path)} {q} && "
    command = (
        f"cd {shlex.quote(posixpath.dirname(path) or '/')} && {fill}{{ t=; command -v timeout >/dev/null 2>&1"
        f' && t="timeout {int(box)}"; $t python3 {shlex.quote(script)} {q} 2>&1 | tail -c {OUTPUT_CHARS}; }};'
        f" rm -f {q}"
    )
    started = time.monotonic()
    try:
        if data is not None:
            await session.write_file(copy, data)
        result = await session.exec(command, box + 10)
    except taskbridge.Cancelled:
        raise
    except Exception as exc:  # noqa: BLE001 - a checker that cannot run is skipped
        print(f"ple: checker {script} skipped: {type(exc).__name__}: {exc}", file=sys.stderr, flush=True)
        result = None
        try:
            await session.exec(f"rm -f {q}", 30)
        except taskbridge.Cancelled:
            raise
        except Exception:  # noqa: BLE001, S110 - the sweep of temporary files removes it later
            pass
    found = _parse(str(result.get("output") or "")) if result is not None else None
    if found is None and time.monotonic() - started >= box / 2:
        state.hung.add(stamp)
        trace.note(session, "checker", f"{posixpath.basename(script)} ran out of time; not run again until it changes")
    return found


async def _cached(session, state: _State, stamp: tuple, path: str, data: bytes) -> Result | None:
    key = (stamp, hashlib.sha256(data).hexdigest())
    if key not in state.seen:
        if _box(session) is None:
            return None
        state.seen[key] = await _run(session, state, stamp, path, data)
    return state.seen[key]


async def scores(session, path: str, new: bytes, read_old) -> tuple[Result | None, Result | None]:
    """The registered checker's results on a candidate and on the version at `path`, which `read_old` reads;
    both None when there is no checker or either run gives no result."""
    state = _states.get(session) if enabled("checker") else None
    script = state.scripts.get(posixpath.normpath(path)) if state is not None else None
    if state is None or script is None or (stamp := await _stamp(session, state, script)) is None:
        return None, None
    ours = await _cached(session, state, stamp, path, new)
    theirs = await _cached(session, state, stamp, path, await read_old()) if ours is not None else None
    if ours is None or theirs is None:
        return None, None
    trace.note(session, "checker-run", f"{ours.passed}/{ours.passed + ours.failed} vs {theirs.passed}")
    return ours, theirs


def merged(score, result: Result):
    """A desk score with a checker's passes added and its violation set."""
    passed = result.passed if score.hard_passed is None else score.hard_passed + result.passed
    known = [v for v in (score.violation, result.violation) if v is not None]
    violation = sum(known) if known else None
    if result.objective is None or not enabled("objective"):
        return replace(score, hard_passed=passed, violation=violation)
    return replace(score, hard_passed=passed, violation=violation, objective=result.objective)


async def findings(session) -> list[str]:
    """One line for each registered checker that finds checks failing in its issued deliverable."""
    state = _states.get(session)
    if state is None or not enabled("checker"):
        return []
    out = []
    for deliverable, script in state.scripts.items():
        info = await probe(session, deliverable)
        if info.kind != "file" or (stamp := await _stamp(session, state, script)) is None:
            continue
        key = (stamp, deliverable, info.size, info.mtime)
        if key not in state.seen:
            if _box(session) is None:
                continue
            state.seen[key] = await _run(session, state, stamp, deliverable, None)
        result = state.seen[key]
        if result is not None and result.failed:
            line = (
                f"{posixpath.basename(script)} finds {result.failed} of {result.passed + result.failed} checks"
                f" failing in {deliverable}"
            )
            out.append(line + (f": {result.detail}" if result.detail else ""))
    return out
