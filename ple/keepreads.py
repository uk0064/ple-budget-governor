"""Tool outputs a compaction removes, saved word for word in the task container and listed in the notes.

Notes written from a long reading keep its gist and lose its exact values: a length, a licence number, a quoted
clause. Each compaction saves the tool outputs it cuts to one file under spill.OUT_DIR, each output headed by its
call, and the notes end with an index of them (a read_file output points to the file itself), so the model can
grep the exact text instead of trusting its notes for it. The notes prompt asks for exact values too.
"""

import json
import posixpath
import sys
import weakref
from dataclasses import dataclass, field

import taskbridge
from ple import spill, trace
from ple.container import atomic_write
from ple.switches import enabled

MIN_CHARS = 200  # a shorter output is not worth a pointer
MAX_BYTES = 20_000_000  # what the saved outputs may take in the container's /tmp, all compactions together
MAX_LISTED = 40  # index lines in the notes; the newest are listed
CALL_CHARS = 200
TRIM_MARK = "[... removed to save context"
KEEP_EXACT = (
    "Copy every value, name, identifier and short quotation you will still need word for word, each with the"
    " file it came from, and mark anything you have not confirmed."
)
HEAD = (
    "\n\nEarlier tool outputs, saved word for word (grep them for exact values, names, IDs and quotations; do not"
    " rely on these notes for them):"
)


@dataclass
class _Kept:
    saved: set[str] = field(default_factory=set)  # tool_call_ids already saved or listed
    lines: list[str] = field(default_factory=list)  # the index, oldest first
    used: int = 0
    files: int = 0
    full: bool = False
    where: dict[str, str] = field(default_factory=dict)  # tool_call_id to the file its output was saved in


_kept: "weakref.WeakKeyDictionary" = weakref.WeakKeyDictionary()
_held: "weakref.WeakKeyDictionary" = weakref.WeakKeyDictionary()  # outputs a trim is cutting, before the cut
SAVED_AT = " Saved word for word in {path}: grep it there."


def new_conversation(session) -> None:
    """Forgets which outputs of the conversation that ended were saved: an endpoint may give the next one's calls
    the same ids, and its notes list only its own. The files stay, and so does what they count for."""
    _held.pop(session, None)
    if (state := _kept.get(session)) is not None:
        state.saved, state.lines, state.where = set(), [], {}


def notes_prompt(prompt: str) -> str:
    """The notes prompt, asking for exact values when `keepreads` is on."""
    try:
        return f"{prompt} {KEEP_EXACT}" if enabled("keepreads") else prompt
    except Exception:  # noqa: BLE001 - the sample's prompt is always right
        return prompt


async def keep(session, cut: list[dict]) -> str:
    """Saves the tool outputs in the `cut` turns and returns the index for the notes; "" when `keepreads` is off,
    nothing was kept, or saving failed. Never raises except on cancellation."""
    if not enabled("keepreads"):
        return ""
    try:
        return await _keep(session, cut)
    except taskbridge.Cancelled:
        raise
    except Exception as exc:  # noqa: BLE001 - the notes go on without the index
        print(f"ple: saved outputs skipped: {type(exc).__name__}: {exc}", file=sys.stderr, flush=True)
        trace.note(session, "keepreads", f"failed: {type(exc).__name__}: {exc}"[:200])
        return ""


def _calls(cut: list[dict]) -> dict[str, tuple[str, str]]:
    calls = {}
    for message in cut:
        for c in message.get("tool_calls") or []:
            function = c.get("function") or {}
            calls[str(c.get("id"))] = (str(function.get("name") or "tool"), str(function.get("arguments") or ""))
    return calls


def _read_path(name: str, arguments: str) -> str | None:
    if name != "read_file":
        return None
    try:
        path = json.loads(arguments).get("path")
    except (ValueError, AttributeError):
        return None
    return path if isinstance(path, str) and path.strip() else None


async def _keep(session, cut: list[dict]) -> str:
    state = _kept.setdefault(session, _Kept())
    calls = _calls(cut)
    chunks, entries, size = [], [], 0
    saved_now: list[str] = []
    line = 1
    for message in cut:
        cid = str(message.get("tool_call_id") or "")
        content = message.get("content")
        if message.get("role") != "tool" or cid in state.saved or not isinstance(content, str):
            continue
        if len(content) < MIN_CHARS or TRIM_MARK in content:
            continue
        name, arguments = calls.get(cid, ("tool", ""))
        call = f"{name} {arguments}"[:CALL_CHARS]
        if (read := _read_path(name, arguments)) is not None:
            state.saved.add(cid)
            entries.append(f"- {read} (read_file: the file itself)")
            continue
        block = f"# {call}\n{content}\n\n"
        data = len(block.encode("utf-8", "replace"))
        if state.used + size + data > MAX_BYTES:
            state.full = True
            continue
        lines = block.count("\n")
        chunks.append(block)
        entries.append((line, line + lines - 2, call))
        state.saved.add(cid)
        saved_now.append(cid)
        line += lines
        size += data
    if chunks:
        state.files += 1
        path = posixpath.join(spill.OUT_DIR, f"read-{state.files:03d}.txt")
        await atomic_write(session, path, "".join(chunks).encode("utf-8", "replace"))
        state.used += size
        state.where |= {cid: path for cid in saved_now}
        entries = [e if isinstance(e, str) else f"- {path} lines {e[0]}-{e[1]}: {e[2]}" for e in entries]
        trace.note(session, "keepreads", f"{len(chunks)} outputs, {size} bytes in {path}")
    else:
        entries = [e for e in entries if isinstance(e, str)]
    state.lines.extend(entries)
    if not state.lines and not state.full:
        return ""
    shown = state.lines[-MAX_LISTED:]
    more = len(state.lines) - len(shown)
    tail = [f"- and {more} earlier outputs in {spill.OUT_DIR}/read-*.txt"] if more else []
    cap = ["- (the storage cap was reached: later outputs were not saved)"] if state.full else []
    return "\n".join([HEAD, *tail, *shown, *cap])


def hold(session, message: dict) -> None:
    """Keeps a tool output a trim is about to cut, for keep_trimmed; nothing when `keepreads` is off."""
    try:
        if enabled("keepreads") and isinstance(message.get("content"), str):
            _held.setdefault(session, {})[str(message.get("tool_call_id") or "")] = message["content"]
    except Exception:  # noqa: BLE001 - the trim goes on without it
        return


async def keep_trimmed(session, messages: list[dict]) -> None:
    """Saves the outputs held by `hold` the way a compaction saves what it cuts, and adds to each cut output
    where it was saved. Never raises except on cancellation."""
    held = _held.pop(session, None)
    if not held or not enabled("keepreads"):
        return
    try:
        whole = [
            {**m, "content": held[str(m.get("tool_call_id") or "")]}
            if m.get("role") == "tool" and str(m.get("tool_call_id") or "") in held
            else m
            for m in messages
            if m.get("role") != "tool" or str(m.get("tool_call_id") or "") in held
        ]
        await _keep(session, whole)
        where = _kept.setdefault(session, _Kept()).where
        for m in messages:
            path = where.get(str(m.get("tool_call_id") or ""))
            if m.get("role") == "tool" and path and str(m.get("tool_call_id") or "") in held:
                m["content"] += SAVED_AT.format(path=path)
    except taskbridge.Cancelled:
        raise
    except Exception as exc:  # noqa: BLE001 - the trim stands without the saved copy
        print(f"ple: saved outputs skipped: {type(exc).__name__}: {exc}", file=sys.stderr, flush=True)
        trace.note(session, "keepreads", f"failed: {type(exc).__name__}: {exc}"[:200])
