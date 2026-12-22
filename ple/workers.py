"""Runs functions in memory-capped subprocesses with a wall-clock timeout and one heavy slot.

A killed or failed worker is a failed step reported as a WorkerResult; it never takes the harness down.
"""

import asyncio
import contextlib
import json
import os
import signal
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

DEFAULT_MEMORY_MB = 2560
MAX_REPLY_BYTES = 64 << 20  # a larger reply would cost the harness the memory the worker cap protects
_PACKAGE_ROOT = str(Path(__file__).resolve().parent.parent)
# Each glibc malloc arena reserves address space, and libraries size thread pools by the host's cores, not the
# container's two CPUs; under RLIMIT_AS both make native libraries fail long before real memory runs out.
WORKER_ENV = {"MALLOC_ARENA_MAX": "2", "OMP_NUM_THREADS": "2"}
MAX_PREEMPTIONS = 3  # after this many restarts a background call keeps the slot until it ends


@dataclass(frozen=True)
class WorkerResult:
    ok: bool
    value: Any = None
    error: str = ""


def _kill_group(pid: int) -> None:
    with contextlib.suppress(ProcessLookupError, PermissionError):
        os.killpg(pid, signal.SIGKILL)


class Workers:
    def __init__(self, *, heavy_slots: int = 1, memory_mb: int = DEFAULT_MEMORY_MB):
        self.memory_mb = memory_mb
        self._slots = heavy_slots
        self._busy = 0
        self._waiting = 0  # foreground calls waiting for a heavy slot
        self._turn = asyncio.Condition()
        self._preemptible: set[asyncio.Task] = set()  # background runs a foreground call may stop

    async def call(
        self, target: str, args: dict, *, timeout_sec: float, heavy: bool = True, background: bool = False
    ) -> WorkerResult:
        """Runs `target` ("package.module:function") with keyword `args` in a worker and returns its result.

        A heavy call waits for the heavy slot. A background call takes it only while no other call is waiting for
        it, so work the trial is waiting on goes ahead of background work; a foreground call that finds a
        background call in the slot stops it, and the background call starts again later (its target must be
        safe to run again), at most MAX_PREEMPTIONS times.
        """
        if not heavy:
            return await self._run(target, args, timeout_sec)
        if not background:
            await self._acquire(False)
            try:
                return await self._run(target, args, timeout_sec)
            finally:
                await self._release()
        for attempt in range(MAX_PREEMPTIONS + 1):
            await self._acquire(True)
            run = asyncio.create_task(self._run(target, args, timeout_sec))
            if attempt < MAX_PREEMPTIONS:
                self._preemptible.add(run)
            try:
                await asyncio.wait({run})
            except asyncio.CancelledError:
                run.cancel()
                await asyncio.gather(run, return_exceptions=True)
                raise
            finally:
                self._preemptible.discard(run)
                await self._release()
            if not run.cancelled():
                return run.result()
        return WorkerResult(ok=False, error="preempted")  # not reached: the last attempt cannot be preempted

    async def _release(self) -> None:
        async with self._turn:
            self._busy -= 1
            self._turn.notify_all()

    async def _acquire(self, background: bool) -> None:
        async with self._turn:
            if not background:
                self._waiting += 1
                if self._busy >= self._slots and self._preemptible:
                    next(iter(self._preemptible)).cancel()
            try:
                await self._turn.wait_for(lambda: self._busy < self._slots and (not background or self._waiting == 0))
            finally:
                if not background:
                    self._waiting -= 1
                    self._turn.notify_all()
            self._busy += 1

    async def _run(self, target: str, args: dict, timeout_sec: float) -> WorkerResult:
        payload = json.dumps({"target": target, "args": args}).encode()
        proc = await asyncio.create_subprocess_exec(
            sys.executable,
            "-m",
            "ple.worker",
            str(self.memory_mb),
            cwd=_PACKAGE_ROOT,
            start_new_session=True,
            env={**os.environ, **WORKER_ENV},
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        reads = [asyncio.create_task(self._read_reply(proc)), asyncio.create_task(proc.stderr.read())]

        async def finish() -> bytes | None:
            with contextlib.suppress(BrokenPipeError, ConnectionResetError):
                proc.stdin.write(payload)
                await proc.stdin.drain()
                proc.stdin.close()
            await proc.wait()
            _kill_group(proc.pid)  # anything the target left running
            out, _ = await asyncio.gather(*reads)
            return out

        try:
            out = await asyncio.wait_for(finish(), timeout_sec)
        except TimeoutError:
            await self._stop(proc, reads)
            return WorkerResult(ok=False, error="timeout")
        except asyncio.CancelledError:
            await self._stop(proc, reads)
            raise
        if out is None:
            return WorkerResult(ok=False, error="reply too large")
        if proc.returncode is not None and proc.returncode < 0:
            return WorkerResult(ok=False, error=f"crashed (signal {-proc.returncode})")
        try:
            reply = json.loads(out)
            if reply.get("ok"):
                return WorkerResult(ok=True, value=reply.get("value"))
            return WorkerResult(ok=False, error=str(reply.get("error", ""))[:500])
        except (ValueError, AttributeError):
            return WorkerResult(ok=False, error=f"exit {proc.returncode}")

    @staticmethod
    async def _read_reply(proc: asyncio.subprocess.Process) -> bytes | None:
        """The worker's stdout, or None (and the worker killed) once it passes MAX_REPLY_BYTES."""
        chunks, size = [], 0
        while chunk := await proc.stdout.read(1 << 16):
            size += len(chunk)
            if size > MAX_REPLY_BYTES:
                _kill_group(proc.pid)
                return None
            chunks.append(chunk)
        return b"".join(chunks)

    @staticmethod
    async def _stop(proc: asyncio.subprocess.Process, reads: list[asyncio.Task]) -> None:
        _kill_group(proc.pid)
        with contextlib.suppress(ProcessLookupError):
            proc.kill()
        await asyncio.shield(proc.wait())
        for task in reads:
            task.cancel()
        await asyncio.gather(*reads, return_exceptions=True)
