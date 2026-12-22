"""Model calls outside the main conversation: a sub-agent's turns, a clean re-reading, a grade.

The agent loop binds its own streaming and usage-reporting calls here when it starts, so these calls use the
same endpoint and spend cap as the loop, and `ple/` needs no model SDK. A side call is never retried: one that
fails (a capacity error included) is logged as skipped. A side call never touches the main conversation or its
prompt-size count. A call that fails, or one whose prompt alone would take spend past nine-tenths of the cap,
gives None and the caller goes on without it.
"""

import json
import sys
import weakref
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

import taskbridge
from ple import trace
from ple.pricing import PRICES, call_cost, model_key

SPEND_SHARE = 0.9  # no side call once this share of the cap is spent


@dataclass
class _Caller:
    stream: Callable[..., Awaitable[Any]]  # (messages, tool_choice, reserve, head) -> reply
    report: Callable[[Any], Awaitable[None]]  # counts a reply's usage
    spend: Any  # the trial's budget.Spend
    margin: Callable[[], float]  # seconds the loop keeps for its closing summary


_ATTR = "_ple_side_calls"
# only for a session that takes no attributes: an entry here holds the loop, which holds the session, so it stays
_callers: "weakref.WeakKeyDictionary[Any, _Caller]" = weakref.WeakKeyDictionary()


def bind(session, stream, report, spend, margin) -> None:
    """Lets side calls use the loop's model calls. They are kept on the session itself, so the loop they hold is
    freed with it."""
    caller = _Caller(stream, report, spend, margin)
    try:
        setattr(session, _ATTR, caller)
    except AttributeError:
        _callers[session] = caller


def _caller(session) -> _Caller | None:
    found = getattr(session, _ATTR, None)
    return found if isinstance(found, _Caller) else _callers.get(session)


def _spent(spend, messages: list[dict]) -> bool:
    """Whether spend, with this call's prompt counted at the input price, would reach SPEND_SHARE of the cap."""
    limit = getattr(spend, "limit_usd", None)
    if not (getattr(spend, "priced", False) and limit):
        return False
    model = getattr(spend, "model", "")
    prompt = call_cost(model, len(json.dumps(messages)) // 4, 0) if model_key(model) in PRICES else 0.0
    return spend.spent_usd + prompt >= SPEND_SHARE * limit


async def ask(session, messages: list[dict], tools: bool = False) -> Any | None:
    """One model call on `messages`, with the loop's tools offered when `tools`; the reply, or None."""
    caller = _caller(session)
    if caller is None or _spent(caller.spend, messages):
        return None
    try:
        reply = await caller.stream(messages, "auto" if tools else "none", caller.margin(), None)
        if getattr(reply, "usage", None) is None:
            caller.spend.add_estimate(len(json.dumps(messages)) // 4)
        else:
            await caller.report(reply)
        trace.note(session, "side-call")
        return reply
    except taskbridge.Cancelled:
        raise
    except Exception as exc:  # noqa: BLE001 - the caller goes on without the answer
        print(f"ple: side call skipped: {type(exc).__name__}: {exc}", file=sys.stderr, flush=True)
        trace.note(session, "skipped", f"side call: {type(exc).__name__}: {exc}"[:200])
        return None
