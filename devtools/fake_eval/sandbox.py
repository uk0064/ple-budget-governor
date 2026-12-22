"""LocalSandbox: carries out evaluator requests in a local folder that stands in for the task container.

Commands run on the host with the folder as their working directory, so this sandbox is for scripted or
replayed models only; a live model belongs in the Docker sandbox.
"""

import asyncio
import base64
import contextlib
import os
import signal
import tempfile
from pathlib import Path

from devtools.fake_eval.http_forward import forward_to_mcp

TRUNCATION_MARKER = "\n[... output truncated ...]\n"
# The evaluator runs commands this long from a script file; macOS caps argv at about 1 MB.
LONG_COMMAND_BYTES = 100_000
READ_CHUNK = 1 << 16


def clip_output(raw: bytes, cap: int, already_truncated: bool = False) -> tuple[str, bool]:
    """Decodes command output, keeping its head and tail when it is over `cap` UTF-8 bytes.

    Invalid UTF-8 becomes replacement characters before bytes are counted, as the evaluator counts them.
    """
    data = raw.decode("utf-8", "replace").encode("utf-8")
    if len(data) <= cap and not already_truncated:
        return data.decode("utf-8"), False
    half = cap // 2
    head = data[:half].decode("utf-8", "ignore")
    tail = data[-half:].decode("utf-8", "ignore")
    return head + TRUNCATION_MARKER + tail, True


class OutputBuffer:
    """Keeps the first and last `window` bytes of a stream and counts the rest."""

    def __init__(self, window: int):
        self.window = window
        self.head = bytearray()
        self.tail = bytearray()
        self.total = 0

    def add(self, chunk: bytes) -> None:
        self.total += len(chunk)
        room = self.window - len(self.head)
        if room > 0:
            self.head += chunk[:room]
            chunk = chunk[room:]
        if chunk:
            self.tail += chunk
            del self.tail[: max(0, len(self.tail) - self.window)]

    def clip(self, cap: int) -> tuple[str, bool]:
        dropped = self.total > len(self.head) + len(self.tail)
        return clip_output(bytes(self.head + self.tail), cap, already_truncated=dropped)


async def run_command(argv: list[str], cwd: str | None, timeout_sec: float, max_output_bytes: int) -> dict:
    """Runs `argv` in its own process group and returns the protocol's exec result fields."""
    proc = await asyncio.create_subprocess_exec(
        *argv,
        cwd=cwd,
        stdin=asyncio.subprocess.DEVNULL,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.STDOUT,
        start_new_session=True,
    )
    buffer = OutputBuffer(2 * max_output_bytes)
    stdout = proc.stdout
    assert stdout is not None

    async def pump() -> None:
        while chunk := await stdout.read(READ_CHUNK):
            buffer.add(chunk)

    def kill_group() -> None:
        with contextlib.suppress(ProcessLookupError, PermissionError):
            os.killpg(proc.pid, signal.SIGKILL)

    reader = asyncio.create_task(pump())
    timed_out = False
    try:
        await asyncio.wait_for(proc.wait(), timeout_sec)
    except TimeoutError:
        timed_out = True
        kill_group()
        await proc.wait()
    except asyncio.CancelledError:
        # The request was cancelled (the time is up): leave nothing running behind it.
        kill_group()
        reader.cancel()
        raise
    # A process that left the group could hold the pipe open; don't wait on it for long.
    with contextlib.suppress(TimeoutError):
        await asyncio.wait_for(reader, 2)
    reader.cancel()
    output, truncated = buffer.clip(max_output_bytes)
    return {
        "exit_code": 124 if timed_out else proc.returncode,
        "output": output,
        "truncated": truncated,
        "timed_out": timed_out,
    }


class LocalSandbox:
    """A local folder standing in for the task container."""

    def __init__(
        self,
        root: Path,
        *,
        mcp_servers: list[dict] | None = None,
        max_output_bytes: int = 100_000,
        max_file_bytes: int = 10_000_000,
    ):
        self.root = Path(root).resolve()
        self.workdir = str(self.root)
        self.mcp_servers = list(mcp_servers or [])
        self.max_output_bytes = max_output_bytes
        self.max_file_bytes = max_file_bytes

    def _resolve(self, path: str) -> Path | None:
        candidate = Path(path)
        if not candidate.is_absolute():
            candidate = self.root / candidate
        resolved = candidate.resolve()
        if resolved == self.root or self.root in resolved.parents:
            return resolved
        return None

    async def exec(self, command: str, timeout_sec: float) -> dict:
        script = None
        if len(command.encode("utf-8")) > LONG_COMMAND_BYTES:
            fd, script = tempfile.mkstemp(prefix="fake-eval-", suffix=".sh")
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(command)
            argv = ["bash", script]
        else:
            argv = ["bash", "-c", command]
        try:
            return await run_command(argv, self.workdir, timeout_sec, self.max_output_bytes)
        finally:
            if script:
                with contextlib.suppress(OSError):
                    os.unlink(script)

    async def read_file(self, path: str) -> dict:
        target = self._resolve(path)
        if target is None:
            return {"ok": False, "error": f"{path}: outside the sandbox"}
        if not target.exists():
            return {"ok": False, "error": f"{path}: no such file"}
        if not target.is_file():
            return {"ok": False, "error": f"{path}: not a regular file"}

        def read() -> tuple[bytes, int]:
            with open(target, "rb") as f:
                return f.read(self.max_file_bytes), target.stat().st_size

        try:
            data, size = await asyncio.to_thread(read)
        except OSError as exc:
            return {"ok": False, "error": f"{path}: {exc.strerror}"}
        return {
            "ok": True,
            "content_b64": base64.b64encode(data).decode("ascii"),
            "size": size,
            "truncated": size > len(data),
        }

    async def write_file(self, path: str, content: bytes, append: bool) -> dict:
        target = self._resolve(path)
        if target is None:
            return {"ok": False, "error": f"{path}: outside the sandbox"}
        if len(content) > self.max_file_bytes:
            return {"ok": False, "error": f"{path}: more than {self.max_file_bytes} bytes in one write"}

        def write() -> int:
            target.parent.mkdir(parents=True, exist_ok=True)
            with open(target, "ab" if append else "wb") as f:
                f.write(content)
            return target.stat().st_size

        try:
            size = await asyncio.to_thread(write)
        except OSError as exc:
            return {"ok": False, "error": f"{path}: {exc.strerror}"}
        return {"ok": True, "size": size}

    async def http(self, method: str, url: str, headers: dict, body: bytes, timeout_sec: float) -> dict:
        return await forward_to_mcp(self.mcp_servers, method, url, headers, body, timeout_sec)
