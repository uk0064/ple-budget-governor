"""DockerSandbox: carries out evaluator requests in a throwaway container with the task folder mounted.

The container has no network, so a live model's commands can't reach the internet or the host. The image is a
stand-in for the task container, not a copy of it: python:3.12-slim-bookworm runs natively on Apple silicon.

Everything the model can touch is treated as hostile. File requests run inside the container, never as host
file operations on the mounted folder, because the model can swap a folder there for a symlink between a host
check and a host open. And the container's own tools may have been replaced, so every docker call has a time
limit and a cap on what it may print.
"""

import asyncio
import base64
import binascii
import contextlib
import os
import posixpath
import secrets
import signal
import time
from pathlib import Path

from devtools.fake_eval.http_forward import forward_to_mcp
from devtools.fake_eval.sandbox import LONG_COMMAND_BYTES, run_command

DEFAULT_IMAGE = "python:3.12-slim-bookworm"
# Grace for `timeout -k` to kill a command that ignores SIGTERM, then for docker exec itself to return.
KILL_AFTER_SEC = 2
HOST_GRACE_SEC = 10
# coreutils `timeout` exits 124 when it stops a command, 137 when it has to kill it.
TIMEOUT_EXIT_CODES = (124, 137)
FILE_REQUEST_TIMEOUT_SEC = 120
# The task container's limits, as the official kit's local check sets them: 2 CPUs, 4 GB of memory, 8 GiB per
# file, and a process limit that grows with this machine's CPUs.
TASK_LIMITS = (
    "--cpus", "2",
    "--memory", "4g",
    "--ulimit", f"fsize={8 << 30}",
    "--pids-limit", str(max(4096, 8 * (os.cpu_count() or 1))),
)  # fmt: skip
# The mounted folder is real disk on this machine, so a runaway writer stops the sandbox at this much growth.
DEFAULT_MAX_WORKDIR_GROWTH_BYTES = 2 << 30
DEFAULT_WATCH_INTERVAL_SEC = 2.0
START_TIMEOUT_SEC = 600
ERROR_CAP_BYTES = 64 * 1024
READ_CHUNK = 1 << 16

READ_SCRIPT = """
if [ ! -e "$1" ]; then echo "$1: no such file" >&2; exit 2; fi
if [ ! -f "$1" ]; then echo "$1: not a regular file" >&2; exit 3; fi
wc -c < "$1"
head -c "$2" "$1" | base64 -w0
"""
WRITE_SCRIPT = """
mkdir -p "$(dirname "$1")" || exit 1
if [ "$2" = append ]; then base64 -d >> "$1"; else base64 -d > "$1"; fi || exit 1
wc -c < "$1"
"""


class DockerError(RuntimeError):
    """A docker call failed, ran too long or printed too much."""


async def _read_capped(stream: asyncio.StreamReader, cap: int) -> bytes:
    data = bytearray()
    while chunk := await stream.read(READ_CHUNK):
        data += chunk
        if len(data) > cap:
            raise DockerError(f"more than {cap} bytes of output")
    return bytes(data)


async def _docker(
    *args: str,
    stdin: bytes | None = None,
    timeout_sec: float = FILE_REQUEST_TIMEOUT_SEC,
    max_output_bytes: int = ERROR_CAP_BYTES,
) -> tuple[int | None, bytes, bytes]:
    """Runs one docker command; kills it if it runs past `timeout_sec` or prints more than the caps."""
    proc = await asyncio.create_subprocess_exec(
        "docker",
        *args,
        stdin=asyncio.subprocess.PIPE if stdin is not None else asyncio.subprocess.DEVNULL,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
        start_new_session=True,
    )
    assert proc.stdout is not None and proc.stderr is not None

    async def feed() -> None:
        if stdin is None or proc.stdin is None:
            return
        try:
            proc.stdin.write(stdin)
            await proc.stdin.drain()
        except (BrokenPipeError, ConnectionResetError):
            pass
        finally:
            proc.stdin.close()

    tasks = [
        asyncio.ensure_future(_read_capped(proc.stdout, max_output_bytes)),
        asyncio.ensure_future(_read_capped(proc.stderr, ERROR_CAP_BYTES)),
        asyncio.ensure_future(feed()),
    ]
    try:
        async with asyncio.timeout(timeout_sec):
            out, err, _ = await asyncio.gather(*tasks)
            await proc.wait()
    except BaseException as exc:
        for task in tasks:
            task.cancel()
        with contextlib.suppress(ProcessLookupError, PermissionError):
            os.killpg(proc.pid, signal.SIGKILL)
        await asyncio.gather(*tasks, return_exceptions=True)
        await proc.wait()
        if isinstance(exc, TimeoutError):
            raise DockerError(f"docker {args[0]} took more than {timeout_sec:g} s") from None
        raise
    return proc.returncode, out, err


def tree_bytes(root: Path, stop_above: int) -> int:
    """Sums file sizes under `root` without following symlinks, stopping early once past `stop_above`."""
    total = 0
    for dirpath, _, filenames in os.walk(root):
        for name in filenames:
            with contextlib.suppress(OSError):
                total += os.lstat(os.path.join(dirpath, name)).st_size
            if total > stop_above:
                return total
    return total


def _error_text(err: bytes, fallback: str) -> str:
    return err.decode("utf-8", "replace").strip()[:2000] or fallback


class DockerSandbox:
    """A container standing in for the task container, with `root` mounted at `workdir`."""

    def __init__(
        self,
        root: Path,
        *,
        workdir: str = "/app",
        image: str = DEFAULT_IMAGE,
        mcp_servers: list[dict] | None = None,
        max_output_bytes: int = 100_000,
        max_file_bytes: int = 10_000_000,
        max_workdir_growth_bytes: int = DEFAULT_MAX_WORKDIR_GROWTH_BYTES,
        watch_interval_sec: float = DEFAULT_WATCH_INTERVAL_SEC,
    ):
        self.root = Path(root).resolve()
        self.workdir = posixpath.normpath(workdir)
        self.image = image
        self.mcp_servers = list(mcp_servers or [])
        self.cid: str | None = None
        self.max_output_bytes = max_output_bytes
        self.max_file_bytes = max_file_bytes
        # The size line plus the base64 of a full-size read, with room to spare.
        self.read_reply_cap = 4 * (max_file_bytes // 3 + 1) + 64
        self.max_workdir_growth_bytes = max_workdir_growth_bytes
        self.watch_interval_sec = watch_interval_sec
        self.stopped_because: str | None = None
        self._watchdog: asyncio.Task | None = None

    async def start(self) -> None:
        code, out, err = await _docker(
            "run", "-d", "--rm", "--init", "--network", "none", *TASK_LIMITS,
            "-v", f"{self.root}:{self.workdir}", "-w", self.workdir,
            self.image, "sleep", "infinity",
            timeout_sec=START_TIMEOUT_SEC,
        )  # fmt: skip
        if code != 0:
            raise DockerError(f"docker run failed: {_error_text(err, 'no error text')}")
        self.cid = out.decode().strip()
        start_bytes = await asyncio.to_thread(tree_bytes, self.root, 1 << 62)
        self._watchdog = asyncio.create_task(self._watch(start_bytes + self.max_workdir_growth_bytes))

    async def _watch(self, limit: int) -> None:
        while self.cid is not None:
            await asyncio.sleep(self.watch_interval_sec)
            if await asyncio.to_thread(tree_bytes, self.root, limit) > limit:
                self.stopped_because = (
                    f"the sandbox was stopped: its workdir grew by more than {self.max_workdir_growth_bytes} bytes"
                )
                with contextlib.suppress(DockerError):
                    await _docker("kill", self.cid)
                return

    async def stop(self) -> None:
        if self._watchdog is not None:
            self._watchdog.cancel()
            await asyncio.gather(self._watchdog, return_exceptions=True)
            self._watchdog = None
        if self.cid is not None:
            with contextlib.suppress(DockerError):
                await _docker("rm", "-f", self.cid)
            self.cid = None

    def _running(self) -> str:
        if self.stopped_because is not None:
            raise DockerError(self.stopped_because)
        if self.cid is None:
            raise DockerError("the sandbox is not started")
        return self.cid

    def _container_path(self, path: str) -> str:
        return posixpath.normpath(posixpath.join(self.workdir, path))

    async def exec(self, command: str, timeout_sec: float) -> dict:
        try:
            cid = self._running()
        except DockerError as exc:
            return {"exit_code": 1, "output": str(exc), "truncated": False, "timed_out": False}
        script = None
        if len(command.encode("utf-8")) > LONG_COMMAND_BYTES:
            # Linux caps one argument at 128 KiB, so a long command runs from a script file in the container.
            script = f"/tmp/fake-eval-{secrets.token_hex(6)}.sh"
            written = await self.write_file(script, command.encode("utf-8"), False)
            if not written["ok"]:
                return {"exit_code": 1, "output": written["error"], "truncated": False, "timed_out": False}
            shell = ["bash", script]
        else:
            shell = ["bash", "-c", command]
        argv = [
            "docker", "exec", "-w", self.workdir, cid,
            # docker exec carries stdout and stderr separately; merging them here keeps their order.
            "sh", "-c", 'exec "$@" 2>&1', "_",
            "timeout", "-k", str(KILL_AFTER_SEC), f"{timeout_sec:g}", *shell,
        ]  # fmt: skip
        started = time.monotonic()
        try:
            result = await run_command(argv, None, timeout_sec + KILL_AFTER_SEC + HOST_GRACE_SEC, self.max_output_bytes)
        finally:
            if script:
                with contextlib.suppress(DockerError):
                    await _docker("exec", cid, "rm", "-f", script)
        if result["exit_code"] in TIMEOUT_EXIT_CODES and time.monotonic() - started >= timeout_sec:
            result.update(exit_code=124, timed_out=True)
        if self.stopped_because is not None and result["exit_code"] != 0:
            # The watchdog killed the container while this command ran: say why, as later commands do.
            result["output"] = "\n".join(part for part in (result["output"], self.stopped_because) if part)
        return result

    async def read_file(self, path: str) -> dict:
        try:
            code, out, err = await _docker(
                "exec", self._running(), "sh", "-c", READ_SCRIPT, "_",
                self._container_path(path), str(self.max_file_bytes),
                max_output_bytes=self.read_reply_cap,
            )  # fmt: skip
        except DockerError as exc:
            return {"ok": False, "error": f"{path}: {exc}"}
        if code != 0:
            return {"ok": False, "error": _error_text(err, f"{path}: read failed")}
        size_line, _, b64 = out.partition(b"\n")
        try:
            size = int(size_line.strip())
            data = base64.b64decode(b64, validate=True)
        except (ValueError, binascii.Error):
            return {"ok": False, "error": f"{path}: the container sent an unreadable reply"}
        if len(data) > self.max_file_bytes:
            return {"ok": False, "error": f"{path}: the container sent more than {self.max_file_bytes} bytes"}
        return {
            "ok": True,
            "content_b64": base64.b64encode(data).decode("ascii"),
            "size": max(size, len(data)),
            "truncated": size > len(data),
        }

    async def write_file(self, path: str, content: bytes, append: bool) -> dict:
        if len(content) > self.max_file_bytes:
            return {"ok": False, "error": f"{path}: more than {self.max_file_bytes} bytes in one write"}
        try:
            code, out, err = await _docker(
                "exec", "-i", self._running(), "sh", "-c", WRITE_SCRIPT, "_",
                self._container_path(path), "append" if append else "write",
                stdin=base64.b64encode(content),
            )  # fmt: skip
        except DockerError as exc:
            return {"ok": False, "error": f"{path}: {exc}"}
        if code != 0:
            return {"ok": False, "error": _error_text(err, f"{path}: write failed")}
        try:
            size = int(out.strip())
        except ValueError:
            return {"ok": False, "error": f"{path}: the container sent an unreadable reply"}
        return {"ok": True, "size": size}

    async def http(self, method: str, url: str, headers: dict, body: bytes, timeout_sec: float) -> dict:
        # The container has no network, so MCP requests go out from the host, to the listed servers only.
        return await forward_to_mcp(self.mcp_servers, method, url, headers, body, timeout_sec)
