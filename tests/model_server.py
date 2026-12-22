"""A local stand-in for a Chat Completions endpoint: serves scripted streamed turns and records each request body."""

import asyncio
import contextlib
import json
from collections.abc import Callable
from dataclasses import dataclass
from http import HTTPStatus

from tests.helpers import free_port


@dataclass
class Slow:
    """A turn the model takes `seconds` to begin answering."""

    seconds: float
    body: bytes


class ScriptedModel:
    def __init__(self, turns: "list[bytes | tuple[int, bytes] | Slow | Callable[[dict], bytes]]"):
        """Each turn is an event stream, a `(status, body)` pair served as JSON, a `Slow` event stream, or a
        function that is given the request's body and returns an event stream."""
        self.turns = list(turns)
        self.requests: list[dict] = []
        self.paths: list[str] = []
        self.port = free_port()
        self.base_url = f"http://127.0.0.1:{self.port}/v1"

    async def _handle(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            head = await reader.readuntil(b"\r\n\r\n")
            self.paths.append(head.decode("latin-1").split(" ")[1])
            length = 0
            for line in head.decode("latin-1").split("\r\n")[1:]:
                name, _, value = line.partition(":")
                if name.strip().lower() == "content-length":
                    length = int(value.strip())
            body = await reader.readexactly(length)
            self.requests.append(json.loads(body) if body else {})
            if self.turns and isinstance(self.turns[0], tuple):
                code, payload = self.turns.pop(0)
                status, kind = f"{code} {HTTPStatus(code).phrase}", "application/json"
            elif self.turns:
                payload, status = self.turns.pop(0), "200 OK"
                kind = "text/event-stream"
                if callable(payload):
                    payload = payload(self.requests[-1])
                if isinstance(payload, Slow):
                    await asyncio.sleep(payload.seconds)
                    payload = payload.body
            else:
                payload, status = b'{"error": {"message": "no more scripted turns"}}', "400 Bad Request"
                kind = "application/json"
            with contextlib.suppress(ConnectionError):  # a caller that stopped waiting has hung up
                writer.write(
                    f"HTTP/1.1 {status}\r\nContent-Type: {kind}\r\nContent-Length: {len(payload)}\r\n"
                    "Connection: close\r\n\r\n".encode()
                    + payload
                )
                await writer.drain()
        finally:
            writer.close()
            with contextlib.suppress(Exception):
                await writer.wait_closed()

    @contextlib.asynccontextmanager
    async def serving(self):
        server = await asyncio.start_server(self._handle, "127.0.0.1", self.port)
        try:
            yield self
        finally:
            server.close()
            await server.wait_closed()
