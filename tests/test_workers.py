import asyncio
import os
import sys
import time

import pytest

from ple import workers as workers_module
from ple.workers import WorkerResult, Workers


def gone(pid: int, wait: float = 3.0) -> bool:
    """Whether the process has ended: no such process, or a zombie its new parent has not reaped yet. A killed
    child is reaped by whoever inherits it, which can take a moment on a busy machine, so this waits up to
    `wait` seconds; a process that was never killed is still there after that."""
    deadline = time.monotonic() + wait
    while True:
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return True
        if _zombie(pid) or time.monotonic() >= deadline:
            return _zombie(pid)
        time.sleep(0.05)


def _zombie(pid: int) -> bool:
    try:
        with open(f"/proc/{pid}/stat") as f:  # Linux only; elsewhere the wait above decides
            return f.read().rsplit(")", 1)[1].split()[0] == "Z"
    except (OSError, IndexError):
        return False


async def test_call_returns_value():
    r = await Workers().call("tests.worker_targets:add", {"a": 1, "b": 2}, timeout_sec=30)
    assert r == WorkerResult(ok=True, value=3)


async def test_exception_is_a_failed_step():
    r = await Workers().call("tests.worker_targets:boom", {}, timeout_sec=30)
    assert not r.ok
    assert r.error.startswith("ValueError: boom")


async def test_timeout_kills_worker_and_its_children(tmp_path):
    pidfile = tmp_path / "child.pid"
    t0 = time.monotonic()
    r = await Workers().call("tests.worker_targets:sleep_with_child", {"pidfile": str(pidfile)}, timeout_sec=1)
    assert r.error == "timeout"
    assert time.monotonic() - t0 < 5
    assert gone(int(pidfile.read_text()))


@pytest.mark.skipif(sys.platform != "linux", reason="RLIMIT_AS is enforced on Linux only")
async def test_memory_cap_fails_the_step():
    r = await Workers(memory_mb=256).call("tests.worker_targets:allocate", {"mib": 1024}, timeout_sec=30)
    assert not r.ok
    assert r.error == "memory"


async def test_crash_reports_signal():
    r = await Workers().call("tests.worker_targets:kill_self", {}, timeout_sec=30)
    assert r.error == "crashed (signal 9)"


async def test_printing_target_does_not_corrupt_the_result():
    r = await Workers().call("tests.worker_targets:noisy", {}, timeout_sec=30)
    assert r == WorkerResult(ok=True, value="quiet result")


async def test_heavy_calls_run_one_at_a_time_and_light_calls_do_not_wait():
    w = Workers()
    heavy = await asyncio.gather(*(w.call("tests.worker_targets:span", {"sec": 0.5}, timeout_sec=30) for _ in range(2)))
    (_, e1), (s2, _) = sorted(r.value for r in heavy)
    assert s2 >= e1
    light = await asyncio.gather(
        *(w.call("tests.worker_targets:span", {"sec": 0.5}, timeout_sec=30, heavy=False) for _ in range(2))
    )
    (_, e1), (s2, _) = sorted(r.value for r in light)
    assert s2 < e1


async def test_cancel_kills_the_worker(tmp_path):
    pidfile = tmp_path / "child.pid"
    task = asyncio.create_task(
        Workers().call("tests.worker_targets:sleep_with_child", {"pidfile": str(pidfile)}, timeout_sec=60)
    )
    while not pidfile.exists() or not pidfile.read_text():
        await asyncio.sleep(0.05)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert gone(int(pidfile.read_text()))


async def test_an_oversized_reply_is_a_failed_step(monkeypatch):
    monkeypatch.setattr(workers_module, "MAX_REPLY_BYTES", 1 << 20)
    r = await Workers().call("tests.worker_targets:big_reply", {"mib": 4}, timeout_sec=30)
    assert not r.ok and r.error == "reply too large"
    assert (await Workers().call("tests.worker_targets:big_reply", {"mib": 0}, timeout_sec=30)).ok


async def test_workers_limit_malloc_arenas_and_threads():
    w = Workers()
    for name, value in (("MALLOC_ARENA_MAX", "2"), ("OMP_NUM_THREADS", "2")):
        result = await w.call("tests.worker_targets:env", {"name": name}, timeout_sec=30, heavy=False)
        assert result.ok and result.value == value, name


async def test_foreground_waiter_goes_before_background(tmp_path):
    w = Workers()
    log = tmp_path / "order.txt"

    def call(name, background, seconds=0.5):
        args = {"path": str(log), "name": name, "seconds": seconds}
        return asyncio.create_task(w.call("tests.worker_targets:mark", args, timeout_sec=30, background=background))

    first = call("bg1", True, 1.0)
    while not log.exists():
        await asyncio.sleep(0.05)
    second = call("bg2", True)
    await asyncio.sleep(0.1)
    third = call("fg", False)
    await asyncio.gather(first, second, third)
    order = log.read_text().split()
    assert order[:2] == ["bg1", "fg"] and sorted(order[2:]) == ["bg1", "bg2"]  # bg1 was stopped and ran again


async def test_cancelled_foreground_waiter_frees_background(tmp_path):
    w = Workers()
    log = tmp_path / "order.txt"
    args = {"path": str(log), "seconds": 0.5}
    first = asyncio.create_task(w.call("tests.worker_targets:mark", {**args, "name": "a"}, timeout_sec=30))
    while not log.exists():
        await asyncio.sleep(0.05)
    waiting = asyncio.create_task(w.call("tests.worker_targets:mark", {**args, "name": "fg"}, timeout_sec=30))
    background = asyncio.create_task(
        w.call("tests.worker_targets:mark", {**args, "name": "bg"}, timeout_sec=30, background=True)
    )
    await asyncio.sleep(0.1)
    waiting.cancel()
    await first
    assert (await asyncio.wait_for(background, 10)).ok
    assert log.read_text().split() == ["a", "bg"]


async def test_foreground_preempts_a_running_background_call(tmp_path):
    w = Workers()
    log = tmp_path / "order.txt"
    background = asyncio.create_task(
        w.call(
            "tests.worker_targets:mark", {"path": str(log), "name": "bg", "seconds": 3}, timeout_sec=30, background=True
        )
    )
    while not log.exists():
        await asyncio.sleep(0.05)
    started = asyncio.get_running_loop().time()
    fg = await w.call("tests.worker_targets:mark", {"path": str(log), "name": "fg", "seconds": 0}, timeout_sec=30)
    assert fg.ok and asyncio.get_running_loop().time() - started < 2.5
    result = await asyncio.wait_for(background, 30)
    assert result.ok and result.value == "bg"
    assert log.read_text().split() == ["bg", "fg", "bg"]


async def test_a_background_call_is_preempted_at_most_a_few_times(tmp_path, monkeypatch):
    monkeypatch.setattr(workers_module, "MAX_PREEMPTIONS", 1)
    w = Workers()
    log = tmp_path / "order.txt"
    background = asyncio.create_task(
        w.call(
            "tests.worker_targets:mark", {"path": str(log), "name": "bg", "seconds": 1}, timeout_sec=30, background=True
        )
    )
    for _ in range(2):
        while log.read_text().split()[-1:] != ["bg"] if log.exists() else True:
            await asyncio.sleep(0.05)
        await w.call("tests.worker_targets:mark", {"path": str(log), "name": "fg", "seconds": 0}, timeout_sec=30)
    assert (await background).ok
    assert log.read_text().split() == ["bg", "fg", "bg", "fg"]
