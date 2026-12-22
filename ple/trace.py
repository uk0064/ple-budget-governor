"""What one trial did, written to its own log: tool counts, the spend split, and each time the harness stepped in.

Event lines are queued where they happen and sent at the next flush, so code that cannot wait can still record
them. `close` adds two closing lines: the tools used and where the spend went.
"""

import asyncio
import weakref
from collections import Counter
from dataclasses import dataclass, field
from typing import Any

from ple.switches import enabled

KINDS = (
    "state",
    "imagetext",
    "compaction",
    "keepreads",
    "provenance",
    "asks",
    "escalate",
    "independent",
    "playbook",
    "rollback",
    "closed",
    "side-call",
    "delegate",
    "reextract",
    "grade",
    "parallel",
    "checker",
    "checker-run",
    "exectest",
    "stubs",
    "stub",
    "scoped",
    "manifest",
    "packages",
    "actions",
    "action",
    "action-done",
    "plateau",
    "first-version",
    "first-version-late",
    "version",
    "standstill",
    "check-note",
    "return",
    "issue",
    "stop",
    "summary",
    "summary-cost",
    "summary-missing",
    "notes",
    "probe",
    "audit",
    "problem",
    "findings",
    "finding",
    "unchecked",
    "kept",
    "skipped",
    "kb",
    "toolbelt",
    "checks",
    "review",
    "bashdesk",
    "ifcwrite",
    "route",
    "selftest",
    "ocr-inferred",
    "settled",
    "downgraded",
    "superseded",
    "outofbounds",
    "stagecompact",
    "record",
    "flagged",
)
REREAD_MIN_TOKENS = 20_000  # uncached tokens beyond the prompt's growth that count as reading it again
CLOSE_TIMEOUT_SEC = 0.5
MAX_ITEMS = 12  # lines one list may add to the log
ITEM_CHARS = 200


@dataclass
class Trace:
    tools: Counter = field(default_factory=Counter)
    events: Counter = field(default_factory=Counter)
    pending: list[str] = field(default_factory=list)
    calls: int = 0
    uncached: int = 0
    cached: int = 0
    output: int = 0
    rereads: int = 0
    reread_tokens: int = 0
    last_prompt: int | None = None


_traces: "weakref.WeakKeyDictionary[Any, Trace]" = weakref.WeakKeyDictionary()


def _for(session) -> Trace:
    found = _traces.get(session)
    if found is None:
        found = _traces[session] = Trace()
    return found


def tool(session, name: str) -> None:
    """Counts one tool call."""
    if enabled("trace"):
        _for(session).tools[str(name)] += 1


def usage(session, prompt_tokens: int, completion_tokens: int, cached_tokens: int) -> None:
    """Counts one model call; `prompt_tokens` include the cached ones, as usage reports count them."""
    if not enabled("trace"):
        return
    t = _for(session)
    uncached = max(0, prompt_tokens - cached_tokens)
    t.calls += 1
    t.uncached += uncached
    t.cached += cached_tokens
    t.output += completion_tokens
    if t.last_prompt is not None:
        again = uncached - max(0, prompt_tokens - t.last_prompt)
        if again >= REREAD_MIN_TOKENS:
            t.rereads += 1
            t.reread_tokens += again
    t.last_prompt = prompt_tokens


def new_conversation(session) -> None:
    """The next call opens a new conversation: its prompt is not the last one grown, so reading it is no re-read."""
    if enabled("trace"):
        _for(session).last_prompt = None


def tokens(session) -> tuple[int, int, int]:
    """The tokens of the trial's calls so far: uncached input, cached input and output."""
    if not enabled("trace"):
        return 0, 0, 0
    t = _for(session)
    return t.uncached, t.cached, t.output


def note(session, kind: str, detail: str = "") -> None:
    """Counts an event and queues its line for the trial's log."""
    if kind not in KINDS:
        raise ValueError(f"unknown event {kind!r}; events are {', '.join(KINDS)}")
    if not enabled("trace"):
        return
    t = _for(session)
    t.events[kind] += 1
    t.pending.append(f"ple: {kind}: {detail}" if detail else f"ple: {kind}")


def items(session, kind: str, texts: list[str]) -> None:
    """One event line for each of the first few texts, each on one line and cut short: what the model was told,
    for a reader of the log to hold against what it did next."""
    for text in texts[:MAX_ITEMS]:
        note(session, kind, " ".join(str(text).split())[:ITEM_CHARS])


def counts(session) -> dict[str, int]:
    """Events so far, by kind."""
    found = _traces.get(session)
    return dict(found.events) if found else {}


async def flush(session) -> None:
    """Sends the queued event lines; a line that cannot be sent is dropped."""
    found = _traces.get(session)
    while found and found.pending:
        line = found.pending.pop(0)
        try:
            await session.log(line)
        except asyncio.CancelledError:
            raise
        except Exception:  # noqa: BLE001, S110 - a log line is worth less than the trial
            pass


def _spend_line(t: Trace, spend) -> str:
    if not getattr(spend, "priced", False):
        money = "unpriced"
    elif getattr(spend, "limit_usd", None) is None:
        money = f"${spend.spent_usd:.2f}, no cap"
    else:
        money = f"${spend.spent_usd:.2f} of ${spend.limit_usd:.2f}"
    return (
        f"ple: spend: {money}, {t.calls} calls, uncached {t.uncached}, cached {t.cached}, output {t.output}, "
        f"re-read {t.rereads} times ({t.reread_tokens} tokens)"
    )


async def _close(session, spend) -> None:
    t = _for(session)
    await flush(session)
    if t.tools:
        used = sorted(t.tools.items(), key=lambda item: (-item[1], item[0]))
        await session.log("ple: tools: " + " ".join(f"{name}={count}" for name, count in used))
    await session.log(_spend_line(t, spend))


async def close(session, spend) -> None:
    """Flushes, then logs the tools line and the spend line. Never raises and never takes long: it also runs
    while a trial is being cancelled."""
    if not enabled("trace"):
        return
    try:
        await asyncio.wait_for(_close(session, spend), CLOSE_TIMEOUT_SEC)
    except Exception:  # noqa: BLE001, S110 - the closing lines are worth less than the trial
        pass
