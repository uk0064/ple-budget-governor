"""Starts a harness serve command and waits until it accepts connections, as the evaluator does."""

import asyncio
import contextlib
import os
import shlex
import socket
import tempfile
from pathlib import Path

from devtools.fake_eval import protocol as P

STDERR_TAIL_CHARS = 2000
POLL_SEC = 0.2
STOP_GRACE_SEC = 5


class ServeStartError(RuntimeError):
    """The serve command exited, or never accepted connections, before the bind deadline."""


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def read_env_file(path: Path) -> dict[str, str]:
    """Reads `KEY=VALUE` lines; blank lines and `#` comments are skipped."""
    env = {}
    for raw in Path(path).read_text().splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        key, sep, value = line.partition("=")
        if not sep:
            raise ValueError(f"{path}: expected KEY=VALUE, got {line[:40]!r}")
        env[key.strip()] = value.strip()
    return env


def _tail(log_path: Path) -> str:
    try:
        return log_path.read_text(errors="replace")[-STDERR_TAIL_CHARS:]
    except OSError:
        return ""


async def _accepts(port: int) -> bool:
    try:
        _, writer = await asyncio.open_connection("127.0.0.1", port)
    except OSError:
        return False
    writer.close()
    with contextlib.suppress(OSError):
        await writer.wait_closed()
    return True


async def launch_serve(
    command: str,
    env: dict[str, str],
    port: int,
    bind_timeout_sec: float = P.START_SEC,
    *,
    log_path: Path | None = None,
) -> asyncio.subprocess.Process:
    """Runs `command` with `env` and returns once `port` accepts connections.

    Output goes to `log_path` (a temporary file when None), so a chatty harness never blocks on a full pipe.
    Raises ServeStartError with the end of that output if the process exits or the deadline passes first.
    """
    if log_path is None:
        fd, name = tempfile.mkstemp(prefix="serve-", suffix=".log")
        os.close(fd)
        log_path = Path(name)
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with log_path.open("wb") as log:  # noqa: ASYNC230 - one local file, opened once before serve starts
        proc = await asyncio.create_subprocess_exec(
            *shlex.split(command), env=env, stdin=asyncio.subprocess.DEVNULL, stdout=log, stderr=log
        )
    deadline = asyncio.get_running_loop().time() + bind_timeout_sec
    while True:
        if proc.returncode is not None or await _poll_exit(proc):
            raise ServeStartError(f"serve exited with code {proc.returncode} before listening:\n{_tail(log_path)}")
        if await _accepts(port):
            return proc
        if asyncio.get_running_loop().time() > deadline:
            await stop_serve(proc)
            raise ServeStartError(f"serve did not accept connections within {bind_timeout_sec:g} s:\n{_tail(log_path)}")
        await asyncio.sleep(POLL_SEC)


async def _poll_exit(proc: asyncio.subprocess.Process) -> bool:
    with contextlib.suppress(TimeoutError):
        await asyncio.wait_for(proc.wait(), 0.01)
    return proc.returncode is not None


async def stop_serve(proc: asyncio.subprocess.Process) -> None:
    """Terminates serve, then kills it if it is still running after a short grace period."""
    if proc.returncode is not None:
        return
    with contextlib.suppress(ProcessLookupError):
        proc.terminate()
    try:
        await asyncio.wait_for(proc.wait(), STOP_GRACE_SEC)
    except TimeoutError:
        with contextlib.suppress(ProcessLookupError):
            proc.kill()
        await proc.wait()
