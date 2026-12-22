"""Reading calls in one reply run together; any other call runs alone, in its place."""

import asyncio

from ple import parallel
from tests.sse import chat_calls, chat_sse
from tests.test_e2e_guard import run_scripted


class Session:
    pass


async def timeline(calls):
    events = []

    async def run_tool(name, args):
        events.append(("start", args["k"]))
        await asyncio.sleep(0.05)
        events.append(("end", args["k"]))
        return f"{name} {args['k']}"

    results = await parallel.run_calls(Session(), run_tool, calls, lambda name: name != "write_file")
    return results, events


def overlapped(events, a, b):
    starts = {k: i for i, (what, k) in enumerate(events) if what == "start"}
    ends = {k: i for i, (what, k) in enumerate(events) if what == "end"}
    return starts[a] < ends[b] and starts[b] < ends[a]


async def test_reads_run_together_and_writes_keep_their_place():
    calls = [("read_file", {"k": 1}), ("kb_search", {"k": 2}), ("write_file", {"k": 3})]
    calls += [("read_file", {"k": 4}), ("read_file", {"k": 5}), ("read_file", "error: bad arguments")]
    results, events = await timeline(calls)
    assert results == [
        "read_file 1",
        "kb_search 2",
        "write_file 3",
        "read_file 4",
        "read_file 5",
        "error: bad arguments",
    ]
    assert overlapped(events, 1, 2) and overlapped(events, 4, 5)
    order = [k for what, k in events]
    assert order.index(3) > max(order.index(1), order.index(2)) and events.index(("end", 3)) < order.index(4)


async def test_parallel_off_runs_one_at_a_time(monkeypatch):
    monkeypatch.setenv("PLE_OFF", "parallel")
    _, events = await timeline([("read_file", {"k": 1}), ("read_file", {"k": 2})])
    assert events == [("start", 1), ("end", 1), ("start", 2), ("end", 2)]


async def test_a_failing_call_raises_after_the_others_finish():
    finished = []

    async def run_tool(name, args):
        if args["k"] == 1:
            raise KeyError("lost")
        await asyncio.sleep(0.02)
        finished.append(args["k"])
        return "ok"

    try:
        await parallel.run_calls(
            Session(), run_tool, [("read_file", {"k": 1}), ("read_file", {"k": 2})], lambda n: True
        )
    except KeyError:
        pass
    else:
        raise AssertionError("the failure was swallowed")
    assert finished == [2]


async def test_three_reads_in_one_reply_come_back_in_order(tmp_path):
    root = tmp_path / "work"
    (root / "specs").mkdir(parents=True)
    for n in (1, 2, 3):
        (root / "specs" / f"s{n}.txt").write_text(f"sheet {n} of the QX set\n")
    reads = [("read_file", {"path": str(root / "specs" / f"s{n}.txt")}) for n in (1, 2, 3)]
    turns = [chat_calls(reads), chat_sse(text="done")]
    _, model, _ = await run_scripted(tmp_path, turns, "Report the sheets.", env={"PLE_OFF": "nudge"})
    tools = [m for m in model.requests[1]["messages"] if m["role"] == "tool"]
    assert [m["tool_call_id"] for m in tools] == ["call_1", "call_2", "call_3"]
    assert [f"sheet {n} of the QX set" in m["content"] for n, m in zip((1, 2, 3), tools)] == [True] * 3
