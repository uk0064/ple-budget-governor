"""A test double that gives a LocalSandbox the Session file API (raising instead of returning error results)."""

import base64
from pathlib import Path

import taskbridge
from devtools.fake_eval.sandbox import LocalSandbox


class SandboxContainer:
    def __init__(self, root: Path, sandbox=None):
        self.sandbox = sandbox or LocalSandbox(Path(root))
        self.workdir = self.sandbox.workdir

    async def exec(self, command: str, timeout_sec: int = 120) -> dict:
        result = await self.sandbox.exec(command, timeout_sec)
        if not result.get("ok", True):
            raise taskbridge.TaskError(result.get("error"))
        return result

    async def read_file(self, path: str) -> bytes:
        result = await self.sandbox.read_file(path)
        if not result.get("ok"):
            raise taskbridge.TaskError(result.get("error"))
        if result.get("truncated"):
            raise taskbridge.TaskError(f"{path} is {result.get('size')} bytes, over the 10 MB a read returns")
        return base64.b64decode(result["content_b64"])

    async def write_file(self, path: str, data: bytes | str, append: bool = False) -> int:
        data = data.encode() if isinstance(data, str) else bytes(data)
        result = await self.sandbox.write_file(path, data, append)
        if not result.get("ok"):
            raise taskbridge.TaskError(result.get("error"))
        return result["size"]
