"""Per-trial counters and event lines in the trial's own log."""

import asyncio
import time

import pytest

from ple import trace


class Session:
    def __init__(self):
        self.lines: list[str] = []

    async def log(self, text: str) -> None:
        self.lines.append(text)


class Spend:
    def __init__(self, spent_usd=0.0, limit_usd=None, priced=True):
        self.spent_usd, self.limit_usd, self.priced = spent_usd, limit_usd, priced


async def test_close_logs_tools_most_used_first():
    s = Session()
    for name in ("bash", "calc", "bash", "read_file", "bash"):
        trace.tool(s, name)
    await trace.close(s, Spend())
    assert s.lines[-2] == "ple: tools: bash=3 calc=1 read_file=1"


async def test_a_reread_is_counted_from_uncached_tokens_beyond_growth():
    s = Session()
    trace.usage(s, 30_000, 100, 0)
    trace.usage(s, 32_000, 100, 30_000)
    trace.usage(s, 33_000, 100, 0)
    await trace.close(s, Spend(2.48, 2.75))
    assert s.lines[-1] == (
        "ple: spend: $2.48 of $2.75, 3 calls, uncached 65000, cached 30000, output 300, re-read 1 times (32000 tokens)"
    )


async def test_the_first_call_is_never_a_reread():
    s = Session()
    trace.usage(s, 50_000, 0, 0)
    await trace.close(s, Spend(0.15, 2.75))
    assert s.lines[-1].endswith("re-read 0 times (0 tokens)")


async def test_the_first_call_of_a_new_conversation_is_never_a_reread():
    s = Session()
    trace.usage(s, 60_000, 0, 59_000)
    trace.new_conversation(s)
    trace.usage(s, 30_000, 0, 0)
    trace.usage(s, 60_000, 0, 0)  # 30,000 of it read again
    await trace.close(s, Spend(0.15, 2.75))
    assert s.lines[-1].endswith("re-read 1 times (30000 tokens)")


async def test_a_small_miss_is_not_a_reread():
    s = Session()
    trace.usage(s, 30_000, 0, 0)
    trace.usage(s, 40_000, 0, 21_000)  # 19,000 uncached, 10,000 of it new
    await trace.close(s, Spend())
    assert s.lines[-1].endswith("re-read 0 times (0 tokens)")


async def test_the_spend_line_says_when_there_is_no_cap_or_no_price():
    s = Session()
    await trace.close(s, Spend(2.48, None))
    assert s.lines[-1].startswith("ple: spend: $2.48, no cap, 0 calls")
    s = Session()
    await trace.close(s, Spend(0.0, None, priced=False))
    assert s.lines[-1].startswith("ple: spend: unpriced, 0 calls")


async def test_notes_are_queued_until_flush_and_counted():
    s = Session()
    trace.note(s, "state", "basis at 12% (budget)")
    assert s.lines == []
    await trace.flush(s)
    assert s.lines == ["ple: state: basis at 12% (budget)"]
    assert trace.counts(s) == {"state": 1}


async def test_a_note_without_detail_is_the_kind_alone():
    s = Session()
    trace.note(s, "stop")
    await trace.flush(s)
    assert s.lines == ["ple: stop"]


async def test_each_item_gets_a_line_of_its_own_on_one_line_and_cut_short():
    s = Session()
    trace.items(s, "finding", ["R3 cites  Pump_Spec_RevA,\nwhich looks superseded", "x" * 300])
    await trace.flush(s)
    assert s.lines == ["ple: finding: R3 cites Pump_Spec_RevA, which looks superseded", "ple: finding: " + "x" * 200]
    assert trace.counts(s) == {"finding": 2}


async def test_only_the_first_items_are_written():
    s = Session()
    trace.items(s, "problem", [f"file {n}: empty" for n in range(40)])
    await trace.flush(s)
    assert len(s.lines) == trace.MAX_ITEMS == 12
    assert s.lines[-1] == "ple: problem: file 11: empty"


def test_an_unknown_kind_is_refused():
    with pytest.raises(ValueError):
        trace.note(Session(), "no-such-kind", "x")


async def test_trace_off_logs_nothing(monkeypatch):
    monkeypatch.setenv("PLE_OFF", "trace")
    s = Session()
    trace.tool(s, "bash")
    trace.usage(s, 100, 10, 0)
    trace.note(s, "state", "x")
    await trace.close(s, Spend())
    assert s.lines == []
    assert trace.counts(s) == {}


async def test_close_never_raises():
    class Broken(Session):
        async def log(self, text):
            raise RuntimeError("socket closed")

    class Slow(Session):
        async def log(self, text):
            await asyncio.sleep(5)

    for s in (Broken(), Slow()):
        trace.tool(s, "bash")
        began = time.monotonic()
        await trace.close(s, Spend())
        assert time.monotonic() - began < 1


async def test_a_version_and_a_standstill_are_known_kinds():
    s = Session()
    trace.note(s, "version", "at 40%")
    trace.note(s, "standstill", "55%, unchanged since 40%")
    await trace.flush(s)
    assert s.lines == ["ple: version: at 40%", "ple: standstill: 55%, unchanged since 40%"]


def test_unchecked_is_a_known_kind():
    assert "unchecked" in trace.KINDS


def test_the_closing_summary_cost_is_a_known_kind():
    assert "summary-cost" in trace.KINDS
