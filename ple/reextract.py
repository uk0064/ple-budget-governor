"""Hard requirements read again from the text they cite, in a clean side call.

The model recorded each requirement while reading in a long conversation; a checker that faithfully tests a
misread limit passes the wrong thing. Here each confirmed hard requirement whose cited project text the index
can read whole is put to the model again with only that text and the requirement's words, and a limit read
differently is reported with both readings. The model owns the record and settles it. At most ALL calls a
trial (MOST with `reextractall` off); the side-call spend line bounds them too, and a failed call stops the pass.
"""

import json
import re
import sys

import taskbridge
from ple import domain, kb, sidecall, trace
from ple.limits import parse_limit, same_limit
from ple.switches import enabled
from ple.units import UnitError

MOST = 6
ALL = 40
TEXT_CHARS = 12_000
SYSTEM = "You read engineering documents exactly and answer only from the text you are given."
ASK = (
    "From the text below ({where}), what does it require for: {text}?\n"
    'Reply with one JSON object and nothing else: {{"limit": "<the comparison and the amount with units, such'
    ' as <= 3 %>", "quote": "<the sentence that states it>"}}, or {{"limit": null}} when the text does not'
    " state it.\n\n{body}"
)
LINE = (
    'A clean reading of {where} gives {rid} `{limit}` ("{quote}"), but {rid} records `{recorded}`; read the'
    " clause again and correct the record or its source."
)
_OBJECT = re.compile(r"\{.*\}", re.DOTALL)


def _reading(text: str) -> tuple[str, str] | None:
    """The limit and quote a reply gives; None when it gives none."""
    match = _OBJECT.search(text or "")
    try:
        found = json.loads(match.group(0)) if match else None
    except ValueError:
        return None
    if not isinstance(found, dict) or not isinstance(found.get("limit"), str) or not found["limit"].strip():
        return None
    quote = found.get("quote") if isinstance(found.get("quote"), str) else ""
    return found["limit"].strip(), " ".join(quote.split())[:200]


async def run(session) -> str:
    """The requirements a clean reading gives a different limit for, one line each; empty when none."""
    if not enabled("reextract"):
        return ""
    try:
        return await _run(session)
    except taskbridge.Cancelled:
        raise
    except Exception as exc:  # noqa: BLE001 - the check goes on without the clean reading
        print(f"ple: clean reading skipped: {type(exc).__name__}: {exc}", file=sys.stderr, flush=True)
        return ""


async def _run(session) -> str:
    state = domain.state_for(session)
    if state is None or state.reqs is None or not enabled("reqs"):
        return ""
    lines, asked = [], 0
    most = ALL if enabled("reextractall") else MOST
    for req in state.reqs.items():
        if asked >= most:
            break
        if req.kind != "hard" or req.limit is None or not req.source or req.status != "confirmed":
            continue
        readings = kb.source_texts(session, req.source)
        if not readings:
            continue
        where, body = readings[0]
        asked += 1
        prompt = ASK.format(where=where, text=req.text, body=body[:TEXT_CHARS])
        reply = await sidecall.ask(
            session, [{"role": "system", "content": SYSTEM}, {"role": "user", "content": prompt}]
        )
        if reply is None:
            break
        found = _reading(getattr(reply, "text", ""))
        if found is None:
            continue
        try:
            same = same_limit(parse_limit(found[0]), req.limit)
        except (UnitError, ValueError, ArithmeticError):
            continue
        trace.note(session, "reextract", f"{req.id}: {'same' if same else 'differs'}")
        if not same:
            lines.append(LINE.format(where=where, rid=req.id, limit=found[0], quote=found[1], recorded=req.limit.text))
    return "\n".join(lines)
