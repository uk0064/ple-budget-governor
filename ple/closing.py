"""Calls that ask the model for text instead of work: the closing summary and the compaction notes.

A call that turns the tools off does not match the prompt cache of the calls before it, so the whole
conversation is priced again. These calls leave the tools on and say in words that they are closed. A reply
that holds a tool call is not the answer, whatever text comes with it: the call is not run, it is answered
with "tools are closed", and the question is asked again. Only when that has not produced text is the call
repeated with the tools off.
"""

import sys
import weakref
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import taskbridge
from ple import trace
from ple.switches import enabled

CLOSED = "Tools are closed now. Answer in text."
ASK = " Tools are closed: answer in text."
MAX_CLOSED_ROUNDS = 2  # calls with the tools on before the one with them off
NOTES_ASK = " Do not call a tool: answer with the notes."
NOTES_RETRY_GROWTH = 0.25  # how much the prompt must grow before a compaction that changed nothing is tried again


async def _say(session, line: str) -> None:
    try:
        await session.log(f"ple: {line}")
    except taskbridge.Cancelled:
        raise
    except Exception:  # noqa: BLE001, S110 - a log line is worth less than the trial
        pass


def _refuse(agent, reply, tidy: Callable[[dict], Any]) -> None:
    """Keeps the reply in the conversation and answers each of its tool calls without running it.

    `tidy` rewrites a call's arguments as the loop does before it sends them back: an endpoint refuses a
    conversation that holds arguments which are not a JSON object, such as a write cut off at the output limit."""
    for call in reply.calls.values():
        tidy(call)
    agent.messages.append(reply.message())
    for call in reply.calls.values():
        agent.messages.append({"role": "tool", "tool_call_id": call["id"], "content": CLOSED})


async def _summary(agent, prompt: str, reserve: float, visible: Callable[[str], str], tidy) -> str:
    agent.messages.append({"role": "user", "content": prompt + ASK})
    tries = 0
    for _ in range(MAX_CLOSED_ROUNDS):
        tries += 1
        reply = await agent.complete(tool_choice="auto", reserve=reserve, head="")
        if not reply.calls:
            if text := visible(reply.text):
                trace.note(agent.session, "summary", f"text on try {tries}")
                return text
            break
        _refuse(agent, reply, tidy)
    tries += 1
    reply = await agent.complete(tool_choice="none", reserve=reserve, head="")
    if text := visible(reply.text):
        trace.note(agent.session, "summary", f"text on try {tries}")
        return text
    trace.note(agent.session, "summary", f"no text after {tries} tries")
    return ""


def _mark(agent) -> tuple[tuple[int, int, int], float] | None:
    """The tokens and the spend counted so far, to cost the calls that follow; None when they cannot be read."""
    try:
        return trace.tokens(agent.session), float(agent.spend.spent_usd)
    except Exception as exc:  # noqa: BLE001 - a log line is worth less than the summary
        _skipped("summary cost", exc)
        return None


def _note_cost(agent, mark) -> None:
    """Says in the trial's log what the closing summary cost: the stop has to leave room for it."""
    try:
        if mark is None:
            return
        uncached, cached, output = (now - then for now, then in zip(trace.tokens(agent.session), mark[0], strict=True))
        cost = agent.spend.spent_usd - mark[1]
        detail = f"${cost:.2f}, uncached {uncached}, cached {cached}, output {output}"
        trace.note(agent.session, "summary-cost", detail)
    except Exception as exc:  # noqa: BLE001 - a log line is worth less than the summary
        _skipped("summary cost", exc)


async def summary(
    agent, prompt: str, reserve: float, visible: Callable[[str], str], tidy: Callable[[dict], Any], at_cap: bool
) -> str | None:
    """Asks the model for its final summary and returns it; "" when no call produced text.

    None when nothing was asked and the caller makes its own call with the tools off: the `cache` switch is
    off, or the loop ended for another reason than the spend cap (`at_cap` is false). Out of time, a tool call
    that had to be refused could use up the seconds the summary has, and the cache saves nothing worth that."""
    if not enabled("cache") or not at_cap:
        return None
    mark = _mark(agent)
    try:
        return await _summary(agent, prompt, reserve, visible, tidy)
    except taskbridge.Cancelled:
        raise
    except Exception as exc:  # noqa: BLE001 - a summary that fails is a summary that did not come
        await _say(agent.session, f"summary skipped: {type(exc).__name__}: {exc}")
        return ""
    finally:
        _note_cost(agent, mark)


async def notes(agent, messages: list[dict], prompt: str, reserve: float, visible: Callable[[str], str]):
    """Asks for notes on `messages`, which stay as they are, and returns the reply that holds them.

    The first call leaves the tools on. If it brings a tool call or no text, its usage is reported and the
    call is repeated once with the tools off; that second reply is returned whatever it holds. The caller
    reports the usage of the reply it gets. None when the `cache` switch is off or a call failed: the caller
    then asks itself."""
    if not enabled("cache"):
        return None
    try:
        reply = await agent.stream([*messages, {"role": "user", "content": prompt + NOTES_ASK}], "auto", reserve)
        if visible(reply.text) and not reply.calls:
            trace.note(agent.session, "notes", "auto")
            return reply
        await agent.report(reply)
        reply = await agent.stream([*messages, {"role": "user", "content": prompt}], "none", reserve)
        if visible(reply.text):
            trace.note(agent.session, "notes", "none")
        return reply
    except taskbridge.Cancelled:
        raise
    except Exception as exc:  # noqa: BLE001 - the caller's own notes call is the fallback
        await _say(agent.session, f"notes skipped: {type(exc).__name__}: {exc}")
        return None


@dataclass
class _Hold:
    at: int | None = None  # the prompt's size when a compaction last changed nothing
    cut_due: bool = False  # the next compaction trims old tool results in place


_holds: "weakref.WeakKeyDictionary[Any, _Hold]" = weakref.WeakKeyDictionary()


def _skipped(what: str, exc: BaseException) -> None:
    print(f"ple: {what} skipped: {type(exc).__name__}: {exc}", file=sys.stderr, flush=True)


def waits(agent) -> bool:
    """Whether to leave the conversation as it is for now, though it is over the compaction point.

    A compaction that changed nothing (the notes came back empty, or there were too few turns to ask) would
    change nothing on the next turn either, and each try costs up to two calls, one of them at the full input
    price. So it is tried again only when the prompt has grown by `NOTES_RETRY_GROWTH` since."""
    try:
        hold = _holds.get(agent.session) if enabled("cache") else None
        return hold is not None and hold.at is not None and agent.prompt_tokens < hold.at * (1 + NOTES_RETRY_GROWTH)
    except Exception as exc:  # noqa: BLE001 - the loop must not end on this
        _skipped("compaction wait", exc)
        return False


def settle(agent, shrunk: bool) -> None:
    """Records how a compaction went: `shrunk` is whether it cut tool results or replaced turns with notes.

    After one that changed nothing, `waits` holds the next one back, and that next one trims old tool results
    in place as the sample does: the notes have failed, and the prompt must not grow without limit."""
    try:
        if enabled("cache"):
            hold = _holds.setdefault(agent.session, _Hold())
            hold.at, hold.cut_due = (None, False) if shrunk else (int(agent.prompt_tokens), True)
    except Exception as exc:  # noqa: BLE001 - the loop must not end on this
        _skipped("compaction record", exc)


def trims(agent) -> bool:
    """Whether a compaction trims old tool results in place: always with the `cache` switch off, as the sample
    does; with it on only after a compaction that changed nothing, because a trim re-prices the whole prompt."""
    try:
        if not enabled("cache"):
            return True
        hold = _holds.get(agent.session)
        return hold is not None and hold.cut_due
    except Exception as exc:  # noqa: BLE001 - the loop must not end on this
        _skipped("compaction trim", exc)
        return False
