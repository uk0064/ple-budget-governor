"""Reading calls in one reply run together.

A reply often asks for several files or searches at once. Consecutive calls whose tools only read run at the
same time, at most MAX_IN_FLIGHT, each its own request to the task container; any other call (a write, a
command, an app action) runs alone in its place, after the calls before it and before the ones after it. The
results come back in the reply's order. A call that raises does so once the calls beside it have finished,
as it would have run alone.
"""

import asyncio

from ple import trace
from ple.switches import enabled

MAX_IN_FLIGHT = 8
READING = ("read_file", "kb_search", "kb_read", "kb_table", "kb_refs", "kb_count", "mcp_find")


def reads(name: str, mcp: dict) -> bool:
    """Whether a tool only reads: the file and index readers, and an app tool its server marks read-only."""
    if name in READING:
        return True
    entry = mcp.get(name)
    annotations = entry[1].get("annotations") if entry else None
    return isinstance(annotations, dict) and annotations.get("readOnlyHint") is True


async def run_calls(session, run_tool, calls: list[tuple[str, dict | str]], read_only) -> list[str]:
    """The result of each `(name, args)` call in order; `args` that is a string is an argument error, and is
    its own result. `read_only(name)` says whether a tool only reads."""
    results: list[str] = []
    i = 0
    while i < len(calls):
        j = i
        if enabled("parallel"):
            while j < len(calls) and isinstance(calls[j][1], dict) and _reads(read_only, calls[j][0]):
                j += 1
        if j - i >= 2:
            results += await _together(run_tool, calls[i:j])
            trace.note(session, "parallel", str(j - i))
            i = j
            continue
        name, args = calls[i]
        results.append(await run_tool(name, args) if isinstance(args, dict) else args)
        i += 1
    return results


def _reads(read_only, name: str) -> bool:
    try:
        return bool(read_only(name))
    except Exception:  # noqa: BLE001 - a tool not known to read runs alone
        return False


async def _together(run_tool, calls: list) -> list:
    gate = asyncio.Semaphore(MAX_IN_FLIGHT)

    async def one(name: str, args: dict) -> str:
        async with gate:
            return await run_tool(name, args)

    done = await asyncio.gather(*(one(name, args) for name, args in calls), return_exceptions=True)
    for outcome in done:
        if isinstance(outcome, BaseException):
            raise outcome
    return list(done)
