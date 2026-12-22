"""Carries out one protocol `http` request from the evaluator's side.

Redirects are never followed, so every URL fetched is one the task's MCP server list allowed. Framing and
routing headers are dropped, as the evaluator drops them.
"""

import asyncio
import base64
import http.client
import urllib.parse

from devtools.fake_eval import protocol as P


def _forward(method: str, url: str, headers: dict, body: bytes, timeout_sec: float) -> dict:
    parts = urllib.parse.urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        return {"ok": False, "error": f"http: not an http(s) URL: {url[:200]}"}
    connection_class = http.client.HTTPSConnection if parts.scheme == "https" else http.client.HTTPConnection
    conn = connection_class(parts.hostname, parts.port, timeout=timeout_sec)
    target = (parts.path or "/") + (f"?{parts.query}" if parts.query else "")
    kept = {
        key: value
        for key, value in headers.items()
        if key.strip().lower() not in P.HOP_HEADERS and not key.strip().lower().startswith("proxy-")
    }
    try:
        conn.request(method, target, body=body or None, headers=kept)
        response = conn.getresponse()
        data = response.read(P.MAX_HTTP_BYTES + 1)
        return {
            "ok": True,
            "status": response.status,
            "headers": dict(response.getheaders()),
            "body_b64": base64.b64encode(data[: P.MAX_HTTP_BYTES]).decode("ascii"),
            "truncated": len(data) > P.MAX_HTTP_BYTES,
        }
    except (OSError, http.client.HTTPException) as exc:
        return {"ok": False, "error": f"http: {type(exc).__name__}: {exc}"}
    finally:
        conn.close()


async def forward(method: str, url: str, headers: dict, body: bytes, timeout_sec: float) -> dict:
    """Returns the protocol's http result fields for the response, or `ok: false` with an error."""
    return await asyncio.to_thread(_forward, method, url, headers, body, timeout_sec)


async def forward_to_mcp(
    servers: list[dict] | None, method: str, url: str, headers: dict, body: bytes, timeout_sec: float
) -> dict:
    """Forwards the request when `url` is under one of the task's MCP servers, and refuses it otherwise."""
    if not servers:
        return {"ok": False, "error": "no MCP servers in the fake evaluator"}
    try:
        allowed = P.mcp_allows(url, servers)
    except P.ProtocolError:
        allowed = False
    if not allowed:
        return {"ok": False, "error": "http: only the task's MCP servers may be called"}
    return await forward(method, url, headers, body, timeout_sec)
