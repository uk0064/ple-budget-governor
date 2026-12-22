"""The crash guard: wraps a harness's solve(session) so every trial ends in `done` with a useful final message.

At the start it reads the deliverable manifest from the instruction and clears temp files left in deliverable
folders. When solve returns, raises or runs out of time, it sweeps temp files again, audits the deliverables
while time allows, and composes the final message: the model's summary, the deliverable list, and why the
harness stopped early if it did.
"""

import asyncio
import contextlib
import dataclasses
import json
import posixpath
import re
import secrets
import shlex
import sys
import time
import traceback
import weakref
from dataclasses import dataclass, field
from typing import Any

import taskbridge
from ple import (
    actions,
    checkers,
    domain,
    exectest,
    grade,
    kb,
    packages,
    provenance,
    safekeep,
    stubforms,
    toolbelt,
    trace,
)
from ple import probe as survey  # `probe` here is the path probe from ple.container
from ple.audit import AuditLine, audit, for_final_message, for_model, problems
from ple.container import PathInfo, atomic_write, checksum, files_in, probe, sweep_temps
from ple.issue import IssueDesk, Score, compare
from ple.manifest import Manifest, extract
from ple.switches import enabled, unknown_off
from ple.workers import Workers

SWEEP_TIMEOUT_SEC = 30
FINALIZE_MIN_SEC = 5
AUDIT_MAX_SEC = 60
NUDGE_MIN_SEC = 180
PUT_BACK_SEC = 60  # for comparing the deliverables with their copies after the independent check
PUT_BACK_TRIES = 2
FIRST_VERSION_TIMEOUT_SEC = 10
LOG_TIMEOUT_SEC = 3  # for the closing log lines about the records
CANCEL_SETTLE_SEC = 1.0

_states: "weakref.WeakKeyDictionary[Any, TrialGuard]" = weakref.WeakKeyDictionary()


@dataclass
class TrialGuard:
    manifest: Manifest
    workers: Workers
    desk: IssueDesk | None
    last_audit: list[AuditLine] | None = None
    nudged: bool = False
    coverage_sent: bool = False
    at_intake: dict[str, PathInfo] = field(default_factory=dict)  # deliverable paths that already existed
    held_at_intake: dict[str, frozenset[str]] = field(default_factory=dict)  # what folder deliverables held
    probe: survey.Probe | None = None  # what the container offers, asked at intake
    stubs: dict[str, PathInfo] = field(default_factory=dict)  # placeholders written at intake, as written


def _log(message: str) -> None:
    print(f"ple: {message}", file=sys.stderr, flush=True)


def _skipped(session, what: str, exc: BaseException) -> None:
    """Says on stderr and in the trial's log that a step was left out."""
    _log(f"{what}: {type(exc).__name__}: {exc}")
    trace.note(
        session,
        "skipped",
        f"{what.removesuffix(' skipped').removesuffix(' failed')}: {type(exc).__name__}: {exc}"[:200].rstrip(": "),
    )


def state_for(session) -> TrialGuard | None:
    return _states.get(session)


STUB_NOTE = (
    "\n\nSo that a file is in place even if the trial is cut short, the harness put a placeholder at each graded"
    " path that did not exist yet: {paths}. Each counts as missing until you replace it with the deliverable."
)


def container_note(session, placeholders: bool = True) -> str:
    """What the intake probe found in the container, for the first message, and with `placeholders` the files the
    harness put in place then; empty when there is nothing to say."""
    state = _states.get(session)
    if state is None:
        return ""
    stubs = STUB_NOTE.format(paths=", ".join(state.stubs)) if state.stubs and placeholders else ""
    return survey.note(state.probe) + stubs


LARGE_IMAGE_KB = 2048
IMAGE_NAMES = ("*.png", "*.jpg", "*.jpeg", "*.gif", "*.bmp", "*.tif", "*.tiff", "*.webp")
LARGE_IMAGES = (
    "large images in the deliverable folders that the instruction does not name: {images}. A grader receives"
    " them too; delete them, or save them smaller if a deliverable needs them"
)


async def _large_images(session, state: TrialGuard) -> list[str]:
    """Images over LARGE_IMAGE_KB in the deliverable folders whose names the instruction does not mention."""
    folders = state.manifest.folders()
    if not folders:
        return []
    names = " -o ".join(f"-iname {shlex.quote(n)}" for n in IMAGE_NAMES)
    roots = " ".join(shlex.quote(f) for f in folders)
    command = (
        f"find {roots} -maxdepth 3 -type f \\( {names} \\) -size +{LARGE_IMAGE_KB}k 2>/dev/null | sort -u | head -20"
    )
    try:
        found = await session.exec(command, 30)
    except taskbridge.Cancelled:
        raise
    except Exception as exc:  # noqa: BLE001 - the images are a nicety
        _skipped(session, "image sweep", exc)
        return []
    instruction = (getattr(session, "instruction", "") or "").lower()
    out = []
    for path in (found.get("output") or "").splitlines():
        path = path.strip()
        if not path or posixpath.basename(path).lower() in instruction:
            continue
        try:
            info = await probe(session, path)
        except taskbridge.Cancelled:
            raise
        except Exception as exc:  # noqa: BLE001 - the image is named without its size
            _skipped(session, "image size", exc)
            info = None
        out.append(f"{path} ({info.size / 1_000_000:.1f} MB)" if info is not None and info.kind == "file" else path)
    return out


def _stub(path: str) -> bytes | None:
    """A valid empty file of the format of `path`; None for a format without one."""
    stem, ext = posixpath.splitext(posixpath.basename(path))
    title = re.sub(r"[-_\s]+", " ", stem).strip().capitalize() or "Deliverable"
    plain = {
        ".csv": b"",
        ".json": b"{}\n",
        ".md": f"# {title}\n".encode(),
        ".txt": f"{title}\n".encode(),
        ".py": f'"""{title}."""\n'.encode(),
    }.get(ext.lower())
    if plain is None and enabled("allstubs"):
        return stubforms.stub(path)
    return plain


async def _write_stubs(session, state: TrialGuard) -> None:
    """Puts a placeholder at each graded file path that does not exist yet; never raises."""
    for d in state.manifest.deliverables:
        data = _stub(d.path) if d.kind == "file" else None
        folder = d.kind == "dir" and enabled("allstubs")
        if (data is None and not folder) or d.path in state.at_intake:
            continue
        try:
            if (await probe(session, d.path)).kind != "missing":
                continue
            if folder:
                await session.exec(f"mkdir -p {shlex.quote(d.path)}", FIRST_VERSION_TIMEOUT_SEC)
                continue
            await atomic_write(session, d.path, data)
            state.stubs[d.path] = await probe(session, d.path)
        except taskbridge.Cancelled:
            raise
        except Exception as exc:  # noqa: BLE001 - a path without a placeholder is as the sample leaves it
            _skipped(session, f"placeholder for {d.path} skipped", exc)
    if state.desk is not None:
        state.desk.stubs = {path: (info.size, info.mtime) for path, info in state.stubs.items()}
    if state.stubs:
        trace.note(session, "stubs", str(len(state.stubs)))
        for path, info in state.stubs.items():
            trace.note(session, "stub", f"{info.size} {path}")  # the run report tells a placeholder left in place


async def _holds_stub(session, state: TrialGuard, path: str) -> bool:
    stub = state.stubs.get(path)
    return stub is not None and await probe(session, path) == stub


def task_files(session) -> list[str]:
    """The files the task shipped, as the intake probe listed them, and the deliverables it asks for."""
    state = _states.get(session)
    if state is None:
        return []
    shipped = [path for path, _ in state.probe.files] if state.probe is not None else []
    return shipped + [d.path for d in state.manifest.deliverables]


async def _scores(session, path: str, new: bytes, read_old) -> tuple[Score, Score]:
    """A new and an old version of a graded file scored together: by the hard requirements bound to the file
    and the checks of its registered checker, then, for a memo whose versions tie on those, by the reviewer
    grade. The old version is read once."""
    kept: list[bytes] = []

    async def old() -> bytes:
        if not kept:
            kept.append(await read_old())
        return kept[0]

    ours, theirs = await domain.scores(session, path, new, old)
    ran = await checkers.scores(session, path, new, old)
    if ran[0] is not None and ran[1] is not None:
        ours, theirs = checkers.merged(ours, ran[0]), checkers.merged(theirs, ran[1])
    if compare((True, ours), (True, theirs))[0] != 0:
        return ours, theirs
    graded = await grade.scores(session, path, new, old)
    if None not in graded:
        ours, theirs = dataclasses.replace(ours, grade=graded[0]), dataclasses.replace(theirs, grade=graded[1])
    return ours, theirs


BASH_KEEP_SEC = 30
BASH_RANK_SEC = BASH_KEEP_SEC * 4  # the ranking after a command, at most
KEEP_DIR = "/tmp/ple-keep"  # outside every graded folder, so a command that packages one never sees the copies


async def _keep_graded(session, files: list[str]) -> dict[str, str]:
    """A copy of each graded file that exists, kept outside the work tree while the command runs: {path: copy}."""
    run = secrets.token_hex(3)
    copies = {p: f"{KEEP_DIR}/{run}-{n}-{posixpath.basename(p)}" for n, p in enumerate(files)}
    q = shlex.quote
    script = f"mkdir -p {q(KEEP_DIR)} && " + " ".join(
        f"[ -f {q(p)} ] && cp -p {q(p)} {q(c)} && printf '%s\\n' {q(p)};" for p, c in copies.items()
    )
    result = await session.exec(script + " true", BASH_KEEP_SEC)
    return {p: copies[p] for p in str(result.get("output") or "").splitlines() if p in copies}


async def _drop_kept(session, kept: dict[str, str]) -> None:
    try:
        await session.exec("rm -f " + " ".join(shlex.quote(c) for c in kept.values()), BASH_KEEP_SEC)
    except taskbridge.Cancelled:
        raise
    except Exception as exc:  # noqa: BLE001 - a copy left behind is a hidden temporary file
        _skipped(session, "kept copies not removed", exc)


async def _rank_rewrites(session, desk: IssueDesk, kept: dict[str, str]) -> list[str]:
    """Offers each graded file the command changed to the desk against the version it replaced, which is put
    back first; one line for each. Content is compared, so a rewrite of the same size in the same second counts."""
    q = shlex.quote
    script = " ".join(
        f"if [ ! -f {q(p)} ]; then printf 'gone %s\\n' {q(p)};"
        f' elif [ "$(cksum < {q(p)})" != "$(cksum < {q(c)})" ]; then printf \'changed %s\\n\' {q(p)}; fi;'
        for p, c in kept.items()
    )
    result = await session.exec(script + " true", BASH_KEEP_SEC)
    lines = []
    for line in str(result.get("output") or "").splitlines():
        what, _, path = line.partition(" ")
        if path not in kept:
            continue
        copy, name = kept[path], posixpath.basename(path)
        if what == "gone":
            await session.exec(f"mv -f {q(copy)} {q(path)}", BASH_KEEP_SEC)
            lines.append(f"{path} was deleted by the command; the issued version was put back")
            trace.note(session, "bashdesk", f"restored {name}")
            continue
        new = await session.read_file(path)
        await session.exec(f"mv -f {q(copy)} {q(path)}", BASH_KEEP_SEC)  # the issued version, to rank against
        try:
            offer = await desk.offer(path, new)
        except BaseException:  # cut short or failed: the command's version stands, as without the desk
            with contextlib.suppress(Exception):
                await session.write_file(path, new)
            raise
        if offer.issued:
            lines.append(offer.reason)
        else:
            lines.append(f"the earlier version of {path} was put back: {offer.reason}")
            trace.note(session, "bashdesk", f"kept the earlier {name}")
    return lines


async def ranked_bash(session, bash, **args) -> str:
    """Runs a `bash` tool call. With `bashdesk` on, each graded file the command changed is offered to the issue
    desk against the version it replaced, which stays when the new one ranks lower, as a `write_file` would be;
    a failure of that step leaves the files as the command left them."""
    state, desk = _states.get(session), desk_for(session)
    files = [d.path for d in state.manifest.deliverables if d.kind == "file"] if state and desk else []
    kept: dict[str, str] = {}
    if files and enabled("bashdesk"):
        try:
            kept = await asyncio.wait_for(_keep_graded(session, files), BASH_KEEP_SEC + 5)
        except taskbridge.Cancelled:
            raise
        except Exception as exc:  # noqa: BLE001 - the command runs as it would without the desk
            _skipped(session, "graded files not kept before a command", exc)
    try:
        result = await bash(**args)
    except Exception:
        if kept:
            await _drop_kept(session, kept)
        raise
    if not kept:
        return result
    try:
        box = min(BASH_RANK_SEC, _left(session) - NUDGE_MIN_SEC / 2)
        if box < 1:
            raise TimeoutError("no time left to rank")
        lines = await asyncio.wait_for(_rank_rewrites(session, desk, kept), box)
    except taskbridge.Cancelled:
        raise
    except Exception as exc:  # noqa: BLE001 - the files stay as the command left them
        _skipped(session, "graded files not ranked after a command", exc)
        lines = ["the graded files were not ranked after this command; they stand as it left them"]
    await _drop_kept(session, kept)
    return result + ("\n" + "\n".join(lines) if lines else "")


def desk_for(session) -> IssueDesk | None:
    """The trial's issue desk, or None when the guard or the `issue` switch is off."""
    state = _states.get(session)
    return state.desk if state and enabled("issue") else None


def _left(session) -> float:
    left = session.time_left()
    return float("inf") if left is None else left


def _checkable(session, state: TrialGuard) -> tuple[bool, bool]:
    """Whether the deliverables are audited, and whether the records' checks want what they hold."""
    return enabled("audit") and bool(state.manifest.deliverables), domain.wants_content(session)


def coverage_once(session) -> str:
    """The coverage pass over the task's own list of asks, the first time it is asked for in a trial; empty
    after that, and when the task lists too few asks to have one."""
    state = _states.get(session)
    if state is None or state.coverage_sent:
        return ""
    note = domain.coverage_note(session)
    state.coverage_sent = bool(note)
    return note


async def check_note(session, *, coverage: bool, sources: bool = True) -> str | None:
    """What the checks find in the deliverables now, as a message for the model; None when there is nothing
    to say or too little time left to act on it.

    The message has up to three parts: the audit's problems with the deliverables (with `audit` on), what the
    engineering records find in them, and, with `coverage`, the coverage pass over the task's asks. The last
    two run even when the task names no deliverable file."""
    state = _states.get(session)
    if state is None or _left(session) <= NUDGE_MIN_SEC:
        return None
    audited, content = _checkable(session, state)
    if not (audited or content or actions.pending(session)):
        return None
    lines: list[AuditLine] = []
    if state.manifest.deliverables:
        box = min(AUDIT_MAX_SEC, _left(session) - NUDGE_MIN_SEC / 2)
        try:
            lines = await _audit_changed(session, state, box, grace=5, content=content)
        except taskbridge.Cancelled:
            raise
        except Exception as exc:  # noqa: BLE001 - a failed audit must not end a trial the model finished
            _skipped(session, "pre-finish audit skipped", exc)
            audited = False
        else:
            state.last_audit = lines
    parts = [actions.note(session)]
    if audited:
        parts.append(for_model(lines))
        _log(f"pre-finish audit: {len(problems(lines))} problems")
        trace.note(session, "audit", f"{len(problems(lines))} problems")
        trace.items(session, "problem", problems(lines))
    try:
        box = max(1.0, min(AUDIT_MAX_SEC, _left(session) - NUDGE_MIN_SEC / 2))
        found = await asyncio.wait_for(domain.findings(session, lines), box)
    except taskbridge.Cancelled:
        raise
    except Exception as exc:  # noqa: BLE001 - the records' checks are worth less than the trial
        _skipped(session, "pre-finish findings skipped", exc)
        found = []
    try:
        found += await asyncio.wait_for(checkers.findings(session), max(1.0, _left(session) - NUDGE_MIN_SEC / 2))
    except taskbridge.Cancelled:
        raise
    except Exception as exc:  # noqa: BLE001 - a checker's report is worth less than the trial
        _skipped(session, "checker findings skipped", exc)
    if enabled("lean") and (images := await _large_images(session, state)):
        found.append(LARGE_IMAGES.format(images=", ".join(images)))
    try:
        files = [d.path for d in state.manifest.deliverables if d.kind == "file"]
        box = max(1.0, _left(session) - NUDGE_MIN_SEC / 2)
        found += await asyncio.wait_for(exectest.findings(session, session.instruction, files), box)
    except taskbridge.Cancelled:
        raise
    except Exception as exc:  # noqa: BLE001 - a test run is worth less than the trial
        _skipped(session, "test runs skipped", exc)
    if enabled("provenance") and sources:
        try:
            box = min(AUDIT_MAX_SEC, max(1.0, _left(session) - NUDGE_MIN_SEC / 2))
            texts = await asyncio.wait_for(domain.deliverable_texts(session, lines), box)
            found += await asyncio.wait_for(provenance.findings(session, texts), box)
        except taskbridge.Cancelled:
            raise
        except Exception as exc:  # noqa: BLE001 - the source check is worth less than the trial
            _skipped(session, "source check skipped", exc)
    if found:
        _log(f"pre-finish findings: {len(found)}")
        trace.note(session, "findings", str(len(found)))
        trace.items(session, "finding", found)
    parts.append(domain.findings_note(found))
    if coverage:
        parts.append(coverage_once(session))
    parts = [p for p in parts if p]
    return "\n\n".join(parts) if parts else None


async def read_back(session) -> list[AuditLine]:
    """The deliverables as they stand, audited and with what they hold; empty when the task names none or too
    little time is left to look."""
    state = _states.get(session)
    if state is None or not state.manifest.deliverables or _left(session) <= NUDGE_MIN_SEC:
        return []
    box = min(AUDIT_MAX_SEC, _left(session) - NUDGE_MIN_SEC / 2)
    state.last_audit = await _audit_changed(session, state, box, grace=5, content=True)
    return state.last_audit


async def keep_copies(session) -> dict[str, str]:
    """Copies the deliverables that exist, the optional ones too, before the independent check works on them:
    {path: copy}; empty when there are none or they could not all be copied."""
    state = _states.get(session)
    if state is None:
        return {}
    try:
        box = min(safekeep.COPY_SEC, _left(session) / 4)
        named = state.manifest.deliverables + getattr(state.manifest, "optional", [])
        return await asyncio.wait_for(safekeep.keep(session, [d.path for d in named]), box)
    except taskbridge.Cancelled:
        raise
    except Exception as exc:  # noqa: BLE001 - without copies there is no check, and the work stands
        _skipped(session, "deliverables not copied", exc)
        return {}


async def drop_copies(session, kept: dict[str, str]) -> None:
    """Removes the copies `keep_copies` made."""
    try:
        await asyncio.wait_for(safekeep.drop(session, kept), safekeep.CLEAR_SEC)
    except taskbridge.Cancelled:
        raise
    except Exception as exc:  # noqa: BLE001 - they lie outside the folders a grader reads
        _skipped(session, "copies not removed", exc)


async def put_back(session, kept: dict[str, str], finished: bool) -> tuple[list[safekeep.Put], bool]:
    """Puts back each deliverable the independent check left missing, empty or unreadable. Returns what was put
    back or could not be, and whether all were compared and are whole. A step that fails is tried once more.
    `finished` is whether the check ended with an answer of its own."""
    state, back = _states.get(session), {}
    if state is None or not kept or session.cancelled.is_set():
        return [], not kept
    until = time.monotonic() + min(PUT_BACK_SEC, _left(session) / 4)
    for tries in range(PUT_BACK_TRIES, 0, -1):
        box = (until - time.monotonic()) / tries
        try:
            async with asyncio.timeout(box):
                async for put in safekeep.put_back(session, kept, state.workers, finished=finished, limit_sec=box):
                    if back.get(put.path) != put:
                        more = f", {put.count} files" if put.count > 1 else ""
                        what = "put back" if put.done else "could not put back"
                        trace.note(session, "independent", f"{what} {put.path}: {put.why}{more}")
                    back[put.path] = put
            if all(put.done for put in back.values()):
                return list(back.values()), True
        except taskbridge.Cancelled:
            raise
        except Exception as exc:  # noqa: BLE001 - the files stay as the check left them
            _skipped(session, "deliverables not compared after the check", exc)
    return list(back.values()), False


async def deliverable_texts(session) -> dict[str, str]:
    """What the deliverables held at the last audit, as text; empty before any audit."""
    state = _states.get(session)
    return await domain.deliverable_texts(session, state.last_audit or []) if state is not None else {}


async def pre_finish_check(session) -> str | None:
    """Checks once before the model finishes; returns the check note, or None when there is nothing to say."""
    state = _states.get(session)
    if state is None or state.nudged or not enabled("nudge") or _left(session) <= NUDGE_MIN_SEC:
        return None
    if not any(_checkable(session, state)) and not actions.pending(session):
        return None
    state.nudged = True
    return await check_note(session, coverage=True)


def compose(text: str, lines: list[AuditLine] | None, failure: str | None, extra: str = "") -> str:
    """The final message: the model's summary (or a note that it gave none), the deliverables, `extra` (the
    engineering records' block), and any failure."""
    parts = []
    if text and text.strip():
        parts.append(text.rstrip())
    elif not failure:
        parts.append("The model gave no final summary.")
    if lines and (listing := for_final_message(lines)):
        parts.append(listing)
    if extra:
        parts.append(extra)
    if failure:
        parts.append(f"The harness stopped early: {failure}.")
    return "\n".join(parts)


def _known_lines(state: TrialGuard | None) -> list[AuditLine] | None:
    """What is known without asking the container: the last audit, or the versions the desk issued."""
    if state is None or not state.manifest.deliverables:
        return None
    if state.last_audit is not None:
        return state.last_audit
    if state.desk is None or not state.desk.issued:
        return None
    return [
        AuditLine(path, "ok" if rec.parsed_ok else "invalid", f"issued, {rec.size} bytes", size=rec.size)
        for path, rec in state.desk.issued.items()
    ]


async def _snapshot(session, manifest: Manifest) -> dict[str, PathInfo]:
    found = {}
    for d in manifest.deliverables:
        info = await probe(session, d.path)
        if info.kind != "missing":
            found[d.path] = info
    return found


async def _held(session, manifest: Manifest) -> dict[str, frozenset[str]]:
    return {d.path: await files_in(session, d.path) for d in manifest.deliverables if d.kind == "dir"}


async def _first_versions(session, state: TrialGuard) -> tuple[list[str], list[str]]:
    async def exists(d) -> bool | None:
        """Whether the model has written a version of `d`; None for an input the task shipped and nobody touched."""
        before = state.at_intake.get(d.path)
        shipped = before is not None and not state.manifest.in_output_folder(d)
        if d.kind == "dir":
            new = await files_in(session, d.path) - state.held_at_intake.get(d.path, frozenset())
            return None if shipped and not new else bool(new)
        info = await probe(session, d.path)
        if before is not None and info == before:
            return None if shipped else False
        if state.stubs.get(d.path) == info:
            return False
        return info.kind == "file" and info.size > 0

    verdicts = await asyncio.gather(*(exists(d) for d in state.manifest.deliverables))
    paths = [d.path for d in state.manifest.deliverables]
    return (
        [p for p, v in zip(paths, verdicts, strict=True) if v],
        [p for p, v in zip(paths, verdicts, strict=True) if v is False],
    )


async def first_versions(session) -> tuple[list[str], list[str]]:
    """The deliverables the model has written a version of, and those it has not.

    A file counts when it is a regular file of more than 0 bytes that is new or changed since the trial began;
    a folder counts when it holds such a file. A path outside the output folders that is as the task shipped
    it is in neither list. Both lists are empty when the container does not answer: an unanswered question
    must not read as missing files."""
    state = _states.get(session)
    if state is None or not state.manifest.deliverables:
        return [], []
    try:
        return await asyncio.wait_for(_first_versions(session, state), FIRST_VERSION_TIMEOUT_SEC)
    except taskbridge.Cancelled:
        raise
    except Exception as exc:  # noqa: BLE001 - not knowing is better than ending the trial
        _skipped(session, "first-version probe skipped", exc)
        return [], []


async def _stamps(session, state: TrialGuard) -> dict[str, tuple]:
    async def stamp(d) -> tuple | None:
        if d.kind == "dir":
            files = await files_in(session, d.path)
            return ("dir", files) if files else None
        info = await probe(session, d.path)
        held = info.kind == "file" and state.stubs.get(d.path) != info
        if not held:
            return None
        crc = await checksum(session, d.path) if enabled("hashstamp") else ""
        return ("file", info.size, crc) if crc else ("file", info.size, info.mtime)

    found = await asyncio.gather(*(stamp(d) for d in state.manifest.deliverables))
    return {d.path: s for d, s in zip(state.manifest.deliverables, found, strict=True) if s is not None}


async def stamps(session) -> dict[str, tuple] | None:
    """A stamp of each deliverable that exists now, to tell whether one has changed since the last look: the
    size and time of a file, the files a folder holds.

    None when the task names no deliverable or the container does not answer: not knowing must not read as
    "nothing changed"."""
    state = _states.get(session)
    if state is None or not state.manifest.deliverables:
        return None
    try:
        return await asyncio.wait_for(_stamps(session, state), FIRST_VERSION_TIMEOUT_SEC)
    except taskbridge.Cancelled:
        raise
    except Exception as exc:  # noqa: BLE001 - not knowing is better than ending the trial
        _skipped(session, "deliverable probe skipped", exc)
        return None


async def missing_deliverables(session) -> list[str]:
    """The deliverables the model has not written a version of yet; see `first_versions`."""
    return (await first_versions(session))[1]


async def _changed(session, state: TrialGuard) -> Manifest:
    """The manifest less the paths outside output folders that are as they were when the trial began: those
    are inputs the instruction happened to name, and the model has not touched them."""
    keep = []
    for d in state.manifest.deliverables:
        before = state.at_intake.get(d.path)
        if before is None or state.manifest.in_output_folder(d) or await probe(session, d.path) != before:
            keep.append(d)
    return dataclasses.replace(state.manifest, deliverables=keep)


async def _audit_changed(
    session, state: TrialGuard, box: float, *, grace: float, content: bool = False
) -> list[AuditLine]:
    async def run() -> list[AuditLine]:
        manifest = await _changed(session, state)
        if not manifest.deliverables:
            return []
        lines = await audit(session, manifest, state.workers, timeout_sec=box, content=content)
        return [
            AuditLine(line.path, "missing", "missing") if await _holds_stub(session, state, line.path) else line
            for line in lines
        ]

    return await asyncio.wait_for(run(), box + grace)


async def _intake(session) -> TrialGuard:
    try:
        manifest = extract(session.instruction, session.workdir)
    except Exception:  # noqa: BLE001 - a manifest bug must not cost the trial
        _log("manifest failed:\n" + traceback.format_exc())
        manifest = Manifest(session.workdir, [])
    paths = ", ".join(d.path for d in manifest.deliverables)
    _log(f"manifest: {len(manifest.deliverables)} deliverables" + (f": {paths}" if paths else ""))
    if names := unknown_off():
        _log(f"PLE_OFF names no switch: {', '.join(names)}")
    workers = Workers()
    desk = None
    if enabled("issue"):
        desk = IssueDesk(
            session,
            manifest,
            workers,
            on_kept=lambda path: trace.note(session, "kept", path),
            scorer=lambda path, new, read_old: _scores(session, path, new, read_old),
        )
    state = TrialGuard(manifest, workers, desk)
    await domain.intake(session, manifest, workers)
    try:
        state.probe = await asyncio.wait_for(survey.run(session, session.workdir), survey.TIMEOUT_SEC + 5)
    except taskbridge.Cancelled:
        raise
    except Exception as exc:  # noqa: BLE001 - the trial runs without the probe
        _skipped(session, "probe skipped", exc)
    if state.probe is not None:
        found = len(state.probe.files) + state.probe.more_files
        trace.note(session, "probe", f"{found} files, {len(state.probe.modules)} modules")
    await _upload_tools(session, state)
    await _upload_site(session, state)
    if manifest.folders():
        try:
            await asyncio.wait_for(sweep_temps(session, manifest.folders()), SWEEP_TIMEOUT_SEC)
        except Exception as exc:  # noqa: BLE001 - a failed sweep is not worth a trial
            _skipped(session, "intake sweep failed", exc)
        try:
            state.at_intake = await asyncio.wait_for(_snapshot(session, manifest), SWEEP_TIMEOUT_SEC)
            state.held_at_intake = await asyncio.wait_for(_held(session, manifest), SWEEP_TIMEOUT_SEC)
        except Exception as exc:  # noqa: BLE001 - without it, every deliverable is audited
            _skipped(session, "intake snapshot failed", exc)
    await kb.intake(session, manifest, workers, register=domain.register_for(session))
    if enabled("stubs"):
        await _write_stubs(session, state)
    return state


async def _upload_site(session, state: TrialGuard) -> None:
    """Copies the pure-Python packages the container lacks from the harness's bundle; never raises."""
    if not enabled("packages") or state.probe is None or not state.probe.python:
        return
    missing = [m for m in survey.MODULES if m not in state.probe.modules]
    try:
        names = await asyncio.wait_for(packages.upload(session, missing, state.probe.python), packages.TIMEOUT_SEC * 2)
    except taskbridge.Cancelled:
        raise
    except Exception as exc:  # noqa: BLE001 - the trial runs without them
        _skipped(session, "package copy skipped", exc)
        return
    if names:
        trace.note(session, "packages", ", ".join(names))
        domain.set_site(session, names)


async def _upload_tools(session, state: TrialGuard) -> None:
    """Uploads the check and solver packages when the container has Python, and tells the records which passed
    their self-test; never raises."""
    names = toolbelt.packages()
    if not names or state.probe is None or not state.probe.python:
        return
    try:
        ready = await asyncio.wait_for(toolbelt.upload(session, names), toolbelt.TIMEOUT_SEC + 10)
    except taskbridge.Cancelled:
        raise
    except Exception as exc:  # noqa: BLE001 - the trial runs without the helpers
        _skipped(session, "toolbelt skipped", exc)
        return
    _log(f"toolbelt: {ready.detail}")
    trace.note(session, "toolbelt", ready.detail)
    domain.set_tools(session, ready.names)


async def _finalize(session, state: TrialGuard) -> list[AuditLine] | None:
    """Sweeps temp files and audits the deliverables, within the time left; never raises."""
    if session.cancelled.is_set() or _left(session) < FINALIZE_MIN_SEC or not state.manifest.deliverables:
        return _known_lines(state)
    try:
        box = min(SWEEP_TIMEOUT_SEC, _left(session) - FINALIZE_MIN_SEC)
        await asyncio.wait_for(sweep_temps(session, state.manifest.folders()), box)
        if not enabled("audit"):
            return None
        box = min(AUDIT_MAX_SEC, _left(session) - 10)
        if box <= 0:
            return _known_lines(state)
        lines = await _audit_changed(session, state, box, grace=1)
        state.last_audit = lines
        return lines
    except Exception as exc:  # noqa: BLE001 - finalize is best effort
        _log(f"final audit skipped: {type(exc).__name__}: {exc}")
        return _known_lines(state)


async def manifest_entries(session, probing: bool = True) -> list[dict]:
    """Each deliverable's state (path, format, required, validation from the last audit, status: missing, stub,
    written or issued), then each app action the instruction asks for with its state. Without `probing` the
    container is not asked: a deliverable the desk issued is `issued`, any other is `unknown`."""
    state = _states.get(session)
    if state is None:
        return []
    audited = {line.path: line for line in state.last_audit or []}
    out: list[dict] = []
    optional = getattr(state.manifest, "optional", [])
    for d in state.manifest.deliverables + optional:
        issued = state.desk.issued.get(d.path) if state.desk is not None else None
        info = await probe(session, d.path) if probing else None
        if info is None:
            status = "issued" if issued is not None else "unknown"
        elif info.kind == "missing":
            status = "missing"
        elif state.stubs.get(d.path) == info:
            status = "stub"
        elif issued is not None and (issued.size, issued.mtime) == (info.size, info.mtime):
            status = "issued"
        else:
            status = "written"
        line = audited.get(d.path)
        validation = (
            "not checked" if line is None else "parses" if line.state == "ok" else f"{line.state}: {line.detail}"
        )
        out.append(
            {
                "path": d.path,
                "format": d.format or d.kind,
                "required": d not in optional,
                "validation": validation,
                "status": status,
            }
        )
    for a in actions.listed(session):
        out.append({"action": a.text, "status": "done" if a.done_by else "pending", "by": a.done_by})
    return out


MAX_LOGGED = 60  # records and flagged documents logged at the end of a trial


LOG_LINE_MAX = 600  # characters in one JSON log line


def _fitted(entry: dict, most: int = LOG_LINE_MAX) -> str:
    """`entry` as one JSON line of at most `most` characters: the longest text field is shortened until it fits,
    so the line always parses."""
    entry = dict(entry)
    while len(line := json.dumps(entry)) > most:
        key = max((k for k, v in entry.items() if isinstance(v, str)), key=lambda k: len(entry[k]), default=None)
        if key is None or not entry[key]:
            return json.dumps({k: v for k, v in entry.items() if not isinstance(v, str) or len(v) < 40})[:most]
        entry[key] = entry[key][: len(entry[key]) * 3 // 4]
    return line


def _log_records(session) -> None:
    """One line in the trial's log for each requirement recorded and each document flagged as not current, as
    the trial ends, for scoring against hand labels; never raises."""
    try:
        state = domain.state_for(session)
        if state is None:
            return
        if state.register is not None:
            for path, why in sorted(state.register.flagged().items())[:MAX_LOGGED]:
                trace.note(session, "flagged", _fitted({"path": path, "why": why[:200]}))
        for r in (state.reqs.items() if state.reqs is not None else [])[:MAX_LOGGED]:
            entry = {"id": r.id, "kind": r.kind, "text": r.text[:200], "limit": r.limit.text if r.limit else None}
            trace.note(session, "record", _fitted({**entry, "source": r.source, "status": r.status}))
    except Exception as exc:  # noqa: BLE001 - a log line is worth less than the trial
        _log(f"records not logged: {type(exc).__name__}: {exc}")


async def _log_manifest(session, probing: bool = True) -> None:
    """One line in the trial's log for each deliverable and app action as the trial ends, then the records;
    never raises."""
    if not enabled("manifestlog"):
        return
    _log_records(session)
    try:
        for entry in await asyncio.wait_for(manifest_entries(session, probing), LOG_TIMEOUT_SEC):
            trace.note(session, "manifest", _fitted(entry))
        await asyncio.wait_for(trace.flush(session), LOG_TIMEOUT_SEC)
    except Exception as exc:  # noqa: BLE001 - a log line is worth less than the trial
        _log(f"manifest not logged: {type(exc).__name__}: {exc}")


async def _log_unchecked(session) -> None:
    """Says in the trial's log why each requirement ends as not checked: the final message gives no reason.
    Never raises and never takes long."""
    try:
        trace.items(session, "unchecked", domain.unchecked(session))
        await asyncio.wait_for(trace.flush(session), LOG_TIMEOUT_SEC)
    except Exception as exc:  # noqa: BLE001 - a log line is worth less than the trial
        _log(f"unchecked requirements not logged: {type(exc).__name__}: {exc}")


def guarded(solve):
    """Wraps `solve(session) -> str` so the trial always ends in `done` with a composed final message."""

    async def handler(session) -> str:
        if not enabled("guard"):
            return await solve(session)
        state = await _intake(session)
        _states[session] = state
        try:
            work = asyncio.create_task(solve(session))
            stop = asyncio.create_task(session.cancelled.wait())
            answer, failure = None, None
            try:
                await asyncio.wait({work, stop}, return_when=asyncio.FIRST_COMPLETED)
                if not work.done():
                    # Time is up: give solve a moment to return its own answer, then stop it.
                    await asyncio.wait({work}, timeout=CANCEL_SETTLE_SEC)
                    if not work.done():
                        work.cancel()
                        await asyncio.wait({work}, timeout=CANCEL_SETTLE_SEC)
                if work.done() and not work.cancelled():
                    exc = work.exception()
                    if exc is None:
                        answer = work.result()
                    elif isinstance(exc, taskbridge.Cancelled):
                        failure = "time is up"
                    else:
                        _log("solve failed:\n" + "".join(traceback.format_exception(exc)))
                        failure = f"{type(exc).__name__}: {exc}"[:500]
                else:
                    failure = "time is up"
            except asyncio.CancelledError:
                work.cancel()
                session.final_message = compose(
                    session.final_message, _known_lines(state), "time is up", domain.final_block(session)
                )
                raise
            finally:
                stop.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await stop
            await kb.close(session)  # the digest stops here, so the final checks have the workers to themselves
            if failure == "time is up" or session.cancelled.is_set():
                lines = _known_lines(state)
                await _log_manifest(session, probing=False)  # the container no longer answers
            else:
                lines = await _finalize(session, state)
                await domain.recheck(session, min(AUDIT_MAX_SEC, _left(session) - FINALIZE_MIN_SEC))
                await _log_manifest(session)
                await _log_unchecked(session)
            text = answer if isinstance(answer, str) and answer else session.final_message
            session.final_message = compose(text, lines, failure, domain.final_block(session))
            return session.final_message
        finally:
            await kb.close(session)

    return handler
