"""run_task: the evaluator's side of the serve protocol, driving one task against a harness.

Frames are checked with the vendored kit protocol module, so a frame the real evaluator would refuse is refused
here too. Requests are carried out by a sandbox object with `exec`, `read_file`, `write_file` and `http`.
"""

import asyncio
import base64
import binascii
import hashlib
import json
import secrets
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

from websockets.asyncio.client import connect
from websockets.exceptions import ConnectionClosed

from devtools.fake_eval import protocol as P

CANCELLED = "cancelled: the time is up"
PAYLOAD_KEYS = frozenset({"content_b64", "body_b64"})
UNPARSED_CHARS = 2000

EndedBy = Literal["done", "error", "closed", "timeout", "malformed"]


@dataclass
class RunResult:
    ended_by: EndedBy
    final_message: str = ""
    cancelled: bool = False
    usage: list[dict] = field(default_factory=list)
    logs: list[str] = field(default_factory=list)
    requests: int = 0
    malformed: int = 0
    peak_in_flight: int = 0


def _digest(b64: str) -> dict:
    try:
        data = base64.b64decode(b64, validate=True)
    except (binascii.Error, ValueError):
        data = b64.encode("utf-8", "replace")
    return {"sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}


def redact(value: Any) -> Any:
    """Replaces every base64 payload with its hash and size, so transcripts hold no file contents."""
    if isinstance(value, dict):
        return {
            key: _digest(item) if key in PAYLOAD_KEYS and isinstance(item, str) else redact(item)
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [redact(item) for item in value]
    return value


def _unparsed(raw: str | bytes) -> dict:
    if isinstance(raw, bytes):
        return {"binary_bytes": len(raw)}
    try:
        return {"unparsed": redact(json.loads(raw))}
    except (ValueError, RecursionError):
        return {"unparsed": raw[:UNPARSED_CHARS]}


class Transcript:
    """One JSON line per frame: seconds since start, direction, and the redacted frame."""

    def __init__(self, path: Path | None, start: float):
        self.start = start
        self.file = None
        if path is not None:
            Path(path).parent.mkdir(parents=True, exist_ok=True)
            self.file = open(path, "w", encoding="utf-8")  # noqa: SIM115 - closed in run_task's finally

    def write(self, direction: str, frame: Any) -> None:
        if self.file is None:
            return
        line = {"t": round(time.monotonic() - self.start, 3), "dir": direction, "frame": redact(frame)}
        self.file.write(json.dumps(line) + "\n")
        self.file.flush()

    def close(self) -> None:
        if self.file is not None:
            self.file.close()


class _Run:
    def __init__(self, ws, sandbox, deadline: float | None, transcript: Transcript, mcp_servers: list[dict]):
        self.ws = ws
        self.sandbox = sandbox
        self.deadline = deadline
        self.transcript = transcript
        self.mcp_servers = mcp_servers
        self.result = RunResult(ended_by="closed")
        self.slots = asyncio.Semaphore(P.MAX_IN_FLIGHT)
        self.send_lock = asyncio.Lock()
        self.tasks: set[asyncio.Task] = set()
        self.in_flight = 0
        self.cancelled = False

    async def send(self, frame: dict) -> None:
        self.transcript.write("out", frame)
        try:
            await self.ws.send(json.dumps(frame))
        except ConnectionClosed:
            pass

    def _clamp(self, timeout_sec: int) -> float:
        if self.deadline is None:
            return timeout_sec
        left = self.deadline - time.monotonic()
        return max(1, min(timeout_sec, left - 2))

    async def _dispatch(self, req: dict) -> dict:
        kind = req["type"]
        if kind == "exec":
            return await self.sandbox.exec(req["command"], self._clamp(req["timeout_sec"]))
        if kind == "read_file":
            return await self.sandbox.read_file(req["path"])
        if kind == "write_file":
            return await self.sandbox.write_file(req["path"], req["content"], req["append"])
        return await self.sandbox.http(
            req["method"], req["url"], req["headers"], req["body"], self._clamp(req["timeout_sec"])
        )

    async def _run_request(self, req: dict) -> None:
        rid = req["id"]
        sent = False

        async def answer(frame: dict) -> None:
            # Answered once: a cancel that lands mid-send must not answer the same id again.
            nonlocal sent
            async with self.send_lock:
                if sent:
                    return
                sent = True
                await self.send(frame)

        try:
            try:
                frame = {"type": "result", "id": rid, **await self._dispatch(req)}
            except Exception as exc:  # noqa: BLE001 - reported to the harness as a failed request
                frame = P.error_result(rid, f"the fake evaluator could not run this request: {type(exc).__name__}")
            await answer(frame)
        except asyncio.CancelledError:
            await answer(P.error_result(rid, CANCELLED))
        finally:
            self.in_flight -= 1
            self.slots.release()

    async def _malformed(self, exc: P.ProtocolError) -> EndedBy | None:
        self.result.malformed += 1
        if exc.rid:
            async with self.send_lock:
                await self.send(P.error_result(exc.rid, str(exc)))
        return "malformed" if self.result.malformed > P.MAX_MALFORMED else None

    async def _handle(self, raw: str | bytes) -> EndedBy | None:
        try:
            message = P.parse_frame(raw)
        except P.ProtocolError as exc:
            self.transcript.write("in", _unparsed(raw))
            return await self._malformed(exc)
        self.transcript.write("in", message)
        kind = message["type"]
        if kind == "done":
            self.result.final_message = str(message.get("final_message") or "")
            return "done"
        if kind == "error":
            self.result.logs.append("harness error: " + str(message.get("message") or "")[:2000])
            return "error"
        if kind == "log":
            self.result.logs.append(str(message.get("text") or "")[: P.MAX_LOG_CHARS])
            return None
        if kind == "usage":
            try:
                self.result.usage.append(P.check_usage(message))
            except P.ProtocolError as exc:
                return await self._malformed(exc)
            return None
        try:
            req = P.check_request(message)
            if req["type"] == "http" and not P.mcp_allows(req["url"], self.mcp_servers):
                raise P.ProtocolError("http: only the task's MCP servers may be called", req["id"])
        except P.ProtocolError as exc:
            return await self._malformed(exc)
        self.result.requests += 1
        if not self.cancelled:
            # Reading stops here while the in-flight limit is reached, as the evaluator's does.
            await self.slots.acquire()
            if self.cancelled:
                self.slots.release()
        if self.cancelled:
            async with self.send_lock:
                await self.send(P.error_result(req["id"], CANCELLED))
            return None
        self.in_flight += 1
        self.result.peak_in_flight = max(self.result.peak_in_flight, self.in_flight)
        task = asyncio.create_task(self._run_request(req))
        self.tasks.add(task)
        task.add_done_callback(self.tasks.discard)
        return None

    async def read_loop(self) -> EndedBy:
        while True:
            try:
                raw = await self.ws.recv()
            except ConnectionClosed:
                return "closed"
            ended = await self._handle(raw)
            if ended:
                return ended

    async def stop_requests(self) -> None:
        tasks = list(self.tasks)
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)

    async def cancel(self) -> None:
        self.cancelled = True
        self.result.cancelled = True
        await self.send({"type": "cancel", "reason": "timeout"})
        await self.stop_requests()


async def run_task(
    url: str,
    instruction: str,
    sandbox,
    *,
    agent_timeout_sec: int | None,
    transcript: Path | None = None,
    mcp_servers: list[dict] | None = None,
    cancel_grace_sec: float = float(P.CANCEL_GRACE_SEC),
) -> RunResult:
    """Sends one task to the harness at `url`, carries out its requests in `sandbox`, and reports how it ended."""
    start = time.monotonic()
    deadline = None if agent_timeout_sec is None else start + agent_timeout_sec
    log = Transcript(transcript, start)
    try:
        async with connect(url, max_size=P.MAX_FRAME_BYTES, ping_interval=None) as ws:
            run = _Run(ws, sandbox, deadline, log, mcp_servers or [])
            await run.send(
                P.task_message(
                    session=secrets.token_hex(8),
                    instruction=instruction,
                    workdir=sandbox.workdir,
                    agent_timeout_sec=agent_timeout_sec,
                    mcp_servers=mcp_servers or [],
                )
            )
            reader = asyncio.create_task(run.read_loop())
            wait = None if deadline is None else max(0.0, deadline - time.monotonic())
            finished, _ = await asyncio.wait({reader}, timeout=wait)
            if not finished:
                await run.cancel()
                finished, _ = await asyncio.wait({reader}, timeout=cancel_grace_sec)
            if finished:
                run.result.ended_by = reader.result()
            else:
                reader.cancel()
                await asyncio.gather(reader, return_exceptions=True)
                run.result.ended_by = "timeout"
            await run.stop_requests()
    finally:
        log.close()
    return run.result
