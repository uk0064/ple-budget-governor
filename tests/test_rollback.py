"""The rollback after a failed model call: its limits, and what it keeps from the first run."""

import asyncio

import pytest

from ple import orchestrator


class Session:
    def __init__(self, left=None):
        self.cancelled = asyncio.Event()
        self.left = left

    def time_left(self):
        return self.left


def failing(session, failures, *, cancel_at=None):
    calls = []

    async def run():
        calls.append(len(calls))
        if cancel_at is not None and len(calls) == cancel_at:
            session.cancelled.set()
        if len(calls) <= failures:
            raise RuntimeError(f"call {len(calls)} refused")
        return "done"

    return run, calls


async def test_a_third_failure_ends_the_trial():
    session = Session()
    orchestrator.restore(session, [{"role": "user", "content": "QX"}])
    run, calls = failing(session, orchestrator.ROLLBACKS + 1)
    with pytest.raises(RuntimeError, match="call 3 refused"):
        await orchestrator.with_rollback(session, run)
    assert len(calls) == orchestrator.ROLLBACKS + 1


async def test_two_failures_roll_back_and_the_third_run_finishes():
    session = Session()
    orchestrator.restore(session, [{"role": "user", "content": "QX"}])
    run, calls = failing(session, orchestrator.ROLLBACKS)
    assert await orchestrator.with_rollback(session, run) == "done" and len(calls) == orchestrator.ROLLBACKS + 1


async def test_a_cancel_during_the_run_ends_it_without_a_rollback():
    session = Session()
    orchestrator.restore(session, [{"role": "user", "content": "QX"}])
    run, calls = failing(session, 1, cancel_at=1)
    with pytest.raises(RuntimeError):
        await orchestrator.with_rollback(session, run)
    assert len(calls) == 1


async def test_a_short_deadline_ends_it_without_a_rollback():
    session = Session(left=orchestrator.ROLLBACK_MIN_SEC - 1)
    orchestrator.restore(session, [{"role": "user", "content": "QX"}])
    run, calls = failing(session, 1)
    with pytest.raises(RuntimeError):
        await orchestrator.with_rollback(session, run)
    assert len(calls) == 1


async def test_a_rollback_keeps_the_first_runs_summary_margin():
    session = Session()
    run, _ = failing(session, 1)
    margins = []

    async def loop():  # as the agent loop starts: its margin from the time left, then its conversation
        margins.append(orchestrator.summary_margin(session, 75.0 if margins else 120.0))
        orchestrator.restore(session, [{"role": "user", "content": "QX"}])
        return await run()

    assert await orchestrator.with_rollback(session, loop) == "done"
    assert margins == [120.0, 120.0]


def test_a_snapshot_over_the_cap_is_not_kept(monkeypatch):
    session = Session()
    small = [{"role": "user", "content": "QX"}]
    orchestrator.restore(session, small)
    monkeypatch.setattr(orchestrator, "SNAPSHOT_MAX_BYTES", 200)
    orchestrator._keep(session, small + [{"role": "user", "content": "x" * 300}])
    assert orchestrator._rollbacks[session].snapshot == small
    orchestrator._keep(session, small + [{"role": "user", "content": "QX2"}])
    assert len(orchestrator._rollbacks[session].snapshot) == 2
