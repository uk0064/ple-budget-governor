"""The reviewer grade: a memo version graded 0-10 in a clean side call, the issue desk's last criterion.

From the check stage on, two versions of a memo deliverable that tie on everything else are ranked by a grade
that a side call gives each against a rubric written once per trial from the instruction. The grader sees only
the instruction, the rubric and the memo, never the conversation that wrote it. Grades are kept by content,
so a version is graded once; at most MOST grades a trial, after which the desk ranks by the other criteria.
"""

import hashlib
import json
import posixpath
import re
import sys
import weakref
from dataclasses import dataclass, field
from typing import Any

import taskbridge
from ple import readback, sidecall, trace
from ple.roundtrip import format_of
from ple.switches import enabled

MOST = 6
MEMOS = (".md", ".txt", ".docx", ".html")
TEXT_CHARS = 20_000
STAGES = ("check", "qa", "issue")
SYSTEM = "You are a senior engineer who grades engineering memos strictly and briefly."
RUBRIC = (
    "Write the rubric you would grade the memo this instruction asks for with: 6 to 10 criteria, one line"
    " each, most important first. Reply with the list only.\n\nInstruction:\n{instruction}"
)
GRADE = (
    "Grade the memo below against the rubric, from 0 (fails it) to 10 (meets every criterion). Reply with one"
    ' JSON object and nothing else: {{"grade": <number>}}.\n\nInstruction:\n{instruction}\n\nRubric:\n{rubric}'
    "\n\nMemo:\n{memo}"
)
_OBJECT = re.compile(r"\{.*\}", re.DOTALL)


@dataclass
class _State:
    rubric: str | None = None  # "" when it could not be written
    grades: dict[str, float | None] = field(default_factory=dict)
    asked: int = 0


_states: "weakref.WeakKeyDictionary[Any, _State]" = weakref.WeakKeyDictionary()


async def scores(session, path: str, new: bytes, read_old) -> tuple[float | None, float | None]:
    """The grades of a new and an old version of the memo at `path`; both None when either has none."""
    if not enabled("reviewgrade") or not path.lower().endswith(MEMOS):
        return None, None
    from ple import orchestrator  # here: the orchestrator imports the guard, which imports this module

    if orchestrator.stage(session) not in STAGES:
        return None, None
    try:
        state = _states.setdefault(session, _State())
        ours = await _grade(session, state, path, new)
        theirs = await _grade(session, state, path, await read_old()) if ours is not None else None
    except taskbridge.Cancelled:
        raise
    except Exception as exc:  # noqa: BLE001 - the desk ranks by the other criteria
        print(f"ple: grading skipped: {type(exc).__name__}: {exc}", file=sys.stderr, flush=True)
        return None, None
    return (ours, theirs) if theirs is not None else (None, None)


async def _rubric(session, state: _State) -> str:
    if state.rubric is None:
        instruction = getattr(session, "instruction", "") or ""
        prompt = RUBRIC.format(instruction=instruction)
        reply = await sidecall.ask(
            session, [{"role": "system", "content": SYSTEM}, {"role": "user", "content": prompt}]
        )
        state.rubric = (getattr(reply, "text", "") or "").strip()[:3000] if reply is not None else ""
    return state.rubric or ""


async def _grade(session, state: _State, path: str, data: bytes) -> float | None:
    key = hashlib.sha256(data).hexdigest()
    if key in state.grades:
        return state.grades[key]
    if state.asked >= MOST:
        return None
    memo = readback.content_of(format_of(path), data, posixpath.basename(path)).text.strip()
    if not memo or not (rubric := await _rubric(session, state)):
        return None
    state.asked += 1
    instruction = getattr(session, "instruction", "") or ""
    prompt = GRADE.format(instruction=instruction, rubric=rubric, memo=memo[:TEXT_CHARS])
    reply = await sidecall.ask(session, [{"role": "system", "content": SYSTEM}, {"role": "user", "content": prompt}])
    grade = _number(getattr(reply, "text", "") if reply is not None else "")
    state.grades[key] = grade
    trace.note(session, "grade", f"{posixpath.basename(path)}: {grade if grade is not None else 'none'}")
    return grade


def _number(text: str) -> float | None:
    match = _OBJECT.search(text or "")
    try:
        found = json.loads(match.group(0)) if match else None
    except ValueError:
        return None
    value = found.get("grade") if isinstance(found, dict) else None
    if isinstance(value, bool) or not isinstance(value, int | float) or not 0 <= value <= 10:
        return None
    return float(value)
