"""Record and replay of model calls at the HTTP layer, so a harness run can be repeated without a live model.

Inactive unless `PLE_CASSETTE` names a cassette file. A cassette holds one JSON line per model call with the
request's method, path and body digest and the response's status, content type and body. Request headers are
never stored, because they carry the API key.
"""

import asyncio
import base64
import hashlib
import json
import os
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import Literal

import httpx2
import openai

# Each lenient-replay divergence prints one line starting with this to stderr, so a run can count them.
DIVERGENCE_MARKER = "ple.replay: divergence"
ENV_PATH = "PLE_CASSETTE"
ENV_MODE = "PLE_CASSETTE_MODE"
MODES = ("record", "replay", "replay-strict")


class CassetteExhausted(RuntimeError):
    """The run made more model calls than the cassette holds."""


class ReplayMismatch(RuntimeError):
    """Strict replay met a model call the cassette has no recording for."""


def request_digest(request: httpx2.Request) -> str:
    """Returns the sha256 of the request body, with JSON bodies canonicalised so key order doesn't matter."""
    body = request.content
    try:
        canonical = json.dumps(json.loads(body), sort_keys=True, separators=(",", ":")).encode()
    except (ValueError, UnicodeDecodeError, RecursionError):
        canonical = body
    return hashlib.sha256(canonical).hexdigest()


class CassetteTransport(httpx2.AsyncBaseTransport):
    """Records model calls to a cassette, or answers them from one without opening a network connection."""

    def __init__(
        self,
        path: Path,
        mode: Literal["record", "replay"],
        *,
        strict: bool = False,
        inner: httpx2.AsyncBaseTransport | None = None,
    ):
        if mode not in ("record", "replay"):
            raise ValueError(f"mode: record or replay, not {mode!r}")
        self.path = Path(path)
        self.mode = mode
        self.strict = strict
        self.inner = inner
        self.divergences = 0
        self._lock = asyncio.Lock()
        self._seq = 0
        self._started = False
        self._lines: list[dict] = []
        self._used: list[bool] = []

    async def handle_async_request(self, request: httpx2.Request) -> httpx2.Response:
        await request.aread()
        if self.mode == "record":
            return await self._record(request)
        return await self._replay(request)

    async def _record(self, request: httpx2.Request) -> httpx2.Response:
        if self.inner is None:
            self.inner = httpx2.AsyncHTTPTransport()
        response = await self.inner.handle_async_request(request)
        try:
            body = await response.aread()
        finally:
            await response.aclose()
        content_type = response.headers.get("content-type", "")
        async with self._lock:
            if not self._started:
                # A recording starts a fresh cassette.
                self.path.parent.mkdir(parents=True, exist_ok=True)
                self.path.write_text("")
                self._started = True
            line = {
                "seq": self._seq,
                "method": request.method,
                "path": request.url.path,
                "request_sha256": request_digest(request),
                "status": response.status_code,
                "content_type": content_type,
                "body_b64": base64.b64encode(body).decode("ascii"),
            }
            self._seq += 1
            with self.path.open("a", encoding="utf-8") as f:
                f.write(json.dumps(line) + "\n")
        return httpx2.Response(response.status_code, headers={"content-type": content_type}, content=body)

    def _load(self) -> None:
        if self._started:
            return
        with self.path.open(encoding="utf-8") as f:
            self._lines = [json.loads(line) for line in f if line.strip()]
        self._used = [False] * len(self._lines)
        self._started = True

    async def _replay(self, request: httpx2.Request) -> httpx2.Response:
        digest = request_digest(request)
        async with self._lock:
            self._load()
            unused = [i for i, used in enumerate(self._used) if not used]
            if not unused:
                raise CassetteExhausted(f"{self.path}: all {len(self._lines)} recorded model calls are used")
            # Matching by digest first keeps replay right when model calls run concurrently.
            match = next((i for i in unused if self._lines[i]["request_sha256"] == digest), None)
            if match is None:
                if self.strict:
                    raise ReplayMismatch(f"{self.path}: no recorded model call matches request {digest[:12]}")
                match = unused[0]
                self.divergences += 1
                print(
                    f"{DIVERGENCE_MARKER}: request {digest[:12]} matches no recorded call;"
                    f" serving recorded call {self._lines[match].get('seq')} instead",
                    file=sys.stderr,
                    flush=True,
                )
            self._used[match] = True
            line = self._lines[match]
        return httpx2.Response(
            line["status"],
            headers={"content-type": line["content_type"]},
            content=base64.b64decode(line["body_b64"]),
        )

    async def aclose(self) -> None:
        if self.inner is not None:
            await self.inner.aclose()


def http_client_from_env(environ: Mapping[str, str] = os.environ) -> httpx2.AsyncClient | None:
    """Returns a model HTTP client that records or replays, or None when `PLE_CASSETTE` is unset."""
    path = environ.get(ENV_PATH)
    if not path:
        return None
    mode = environ.get(ENV_MODE) or "replay"
    if mode not in MODES:
        raise ValueError(f"{ENV_MODE}: one of {', '.join(MODES)}, not {mode!r}")
    transport = CassetteTransport(
        Path(path), "record" if mode == "record" else "replay", strict=mode == "replay-strict"
    )
    return openai.DefaultAsyncHttpx2Client(transport=transport)
