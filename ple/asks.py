"""The ask review: one clean side call at check reads the deliverables against the instructions.

The model that wrote the deliverables judges them from inside a long conversation and tends to find them
complete. A clean call that sees only the instructions, the names of the files the task shipped and the
deliverables' text names the instructions left unanswered, the determinations the deliverables make (pass or
fail, go or no-go, a yes or no) with the fact that would overturn each, and the documents they rely on that the
task did not ship. The model does the checking with its own tools; this only says where to look. Once a trial.
"""

import json
import re
import sys
import weakref

import taskbridge
from ple import sidecall, trace
from ple.switches import enabled

MIN_WORDS = 120  # a stub is not worth a review
TEXT_CHARS = 40_000
MAX_FILES = 200
MAX_MISSING, MAX_CONCLUSIONS, MAX_ABSENT = 6, 3, 5
ITEM_CHARS = 200
SYSTEM = (
    "You review an engineer's deliverables against the task's instructions. You answer only from the text you"
    " are given."
)
ASK = """Below are a task's instructions, the names of the files the task shipped, and the text of the \
deliverables written for it.

Reply with one JSON object and nothing else:
{{"missing": [{{"ask": "<an instruction the deliverables do not answer, or answer only in part, in a few words>", \
"why": "<what is missing>"}}],
 "conclusions": [{{"claim": "<a determination the deliverables make: pass or fail, go or no-go, approve or \
reject, compliant or not, a yes or no answer>", "challenge": "<the specific fact in the shipped files that would \
make it wrong, to be checked>"}}],
 "absent": ["<a document the instructions or the deliverables rely on that is not among the shipped files>"]}}
Use [] where there is nothing. Judge only from the text given.

Instructions:
{instruction}

Shipped files:
{files}

Deliverables:
{deliverables}"""
HEAD = "An independent read of your deliverables against the instructions found:"
CONCLUSIONS = "Before you keep each conclusion, try to prove it wrong: re-open the source that decides it and check:"
ABSENT = (
    "Referenced but not among the project files: {names}; say so in the deliverable instead of assuming their content."
)
_OBJECT = re.compile(r"\{.*\}", re.DOTALL)
_done: "weakref.WeakKeyDictionary" = weakref.WeakKeyDictionary()  # the trials whose review ran


def _short(value) -> str:
    return " ".join(str(value or "").split())[:ITEM_CHARS]


def _items(found: dict, key: str) -> list:
    value = found.get(key)
    return value if isinstance(value, list) else []


def render(found: dict) -> str:
    """The note for a parsed reply; empty when it names nothing."""
    lines = []
    for item in _items(found, "missing")[:MAX_MISSING]:
        if isinstance(item, dict) and _short(item.get("ask")):
            why = _short(item.get("why"))
            lines.append(f"- Not answered: {_short(item['ask'])}" + (f" ({why})" if why else ""))
    claims = [
        f"- {_short(c['claim'])}: check {_short(c.get('challenge'))}"
        for c in _items(found, "conclusions")[:MAX_CONCLUSIONS]
        if isinstance(c, dict) and _short(c.get("claim")) and _short(c.get("challenge"))
    ]
    if claims:
        lines += [CONCLUSIONS, *claims]
    names = [_short(n) for n in _items(found, "absent")[:MAX_ABSENT] if _short(n)]
    if names:
        lines.append(ABSENT.format(names=", ".join(names)))
    return "\n".join([HEAD, *lines]) if lines else ""


def _parsed(text: str) -> dict | None:
    match = _OBJECT.search(text or "")
    try:
        found = json.loads(match.group(0)) if match else None
    except ValueError:
        return None
    return found if isinstance(found, dict) else None


async def brief(session, texts: dict[str, str], files: list[str]) -> str:
    """The review's note for the deliverables' `texts` (path to text) and the task's shipped `files`, once a
    trial; empty when `asks` is off, it already ran, the deliverables are a stub, or the reply says nothing.
    Never raises except on cancellation."""
    if not enabled("asks") or _done.get(session):
        return ""
    words = sum(len(t.split()) for t in texts.values())
    if words < MIN_WORDS:
        return ""
    _done[session] = True
    try:
        return await _brief(session, texts, files)
    except taskbridge.Cancelled:
        raise
    except Exception as exc:  # noqa: BLE001 - the check goes on without the review
        print(f"ple: ask review skipped: {type(exc).__name__}: {exc}", file=sys.stderr, flush=True)
        trace.note(session, "asks", f"skipped: {type(exc).__name__}: {exc}"[:200])
        return ""


async def _brief(session, texts: dict[str, str], files: list[str]) -> str:
    body, used = [], 0
    for path, text in texts.items():
        part = f"--- {path}\n{text[: max(0, TEXT_CHARS - used)]}"
        body.append(part)
        used += len(part)
        if used >= TEXT_CHARS:
            break
    ask = ASK.format(
        instruction=getattr(session, "instruction", "") or "",
        files="\n".join(files[:MAX_FILES]) or "(none)",
        deliverables="\n\n".join(body),
    )
    reply = await sidecall.ask(session, [{"role": "system", "content": SYSTEM}, {"role": "user", "content": ask}])
    found = _parsed(getattr(reply, "text", "") or "") if reply is not None else None
    if found is None:
        trace.note(session, "asks", "no answer")
        return ""
    counts = [len(_items(found, k)) for k in ("missing", "conclusions", "absent")]
    trace.note(session, "asks", "{} missing, {} conclusions, {} absent".format(*counts))
    return render(found)
