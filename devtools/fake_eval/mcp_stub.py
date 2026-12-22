"""StubMCPServer: a tiny project app that speaks MCP over streamable HTTP, for harness tests.

Modelled on the official kit's check stub: JSON-RPC over POST, answered as server-sent events, with a batch
answered as a batch. It records every method it receives and every `record_action` call, so a test can see
what the harness did in the app.
"""

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Self

SESSION_ID = "fake-eval"
SECRET_WORD_TOOL = {
    "name": "secret_word",
    "description": "Returns the secret word.",
    "inputSchema": {"type": "object", "properties": {}},
}
RECORD_ACTION_TOOL = {
    "name": "record_action",
    "description": "Records an action taken in the project app, such as sending a message.",
    "inputSchema": {"type": "object", "additionalProperties": True},
}


class StubMCPServer:
    """Runs the stub app on 127.0.0.1 in a background thread for the length of a `with` block."""

    def __init__(self, word: str = "MCP-STUB"):
        self.word = word
        self.methods: list[str] = []
        self.actions: list[dict] = []
        self.url = ""
        self._lock = threading.Lock()
        self._server: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None

    def descriptor(self) -> dict:
        return {"name": "apps", "url": self.url, "transport": "streamable-http"}

    def _call_tool(self, params: dict) -> dict | None:
        name = params.get("name")
        if name == SECRET_WORD_TOOL["name"]:
            text = self.word
        elif name == RECORD_ACTION_TOOL["name"]:
            arguments = params.get("arguments")
            with self._lock:
                self.actions.append(arguments if isinstance(arguments, dict) else {})
            text = "recorded"
        else:
            return None
        return {"content": [{"type": "text", "text": text}], "isError": False}

    def answer(self, message: dict) -> dict | None:
        """Returns the JSON-RPC reply to `message`, or None for a notification."""
        method = message.get("method")
        with self._lock:
            self.methods.append(str(method))
        if "id" not in message:
            return None
        params = message.get("params") if isinstance(message.get("params"), dict) else {}
        if method == "initialize":
            result = {
                "protocolVersion": params.get("protocolVersion", "2025-06-18"),
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "apps", "version": "1"},
            }
        elif method == "ping":
            result = {}
        elif method == "tools/list":
            result = {"tools": [SECRET_WORD_TOOL, RECORD_ACTION_TOOL]}
        elif method == "tools/call":
            result = self._call_tool(params)
            if result is None:
                return {"jsonrpc": "2.0", "id": message["id"], "error": {"code": -32602, "message": "unknown tool"}}
        else:
            return {"jsonrpc": "2.0", "id": message["id"], "error": {"code": -32601, "message": "unknown method"}}
        return {"jsonrpc": "2.0", "id": message["id"], "result": result}

    def __enter__(self) -> Self:
        stub = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                try:
                    body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
                except ValueError:
                    return self.reply(400)
                batch = body if isinstance(body, list) else [body]
                answers = [a for m in batch if isinstance(m, dict) and (a := stub.answer(m)) is not None]
                if not answers:
                    return self.reply(202)
                data = answers if isinstance(body, list) else answers[0]
                self.reply(200, b"event: message\ndata: " + json.dumps(data).encode() + b"\n\n")

            def do_GET(self):
                self.reply(405)

            def do_DELETE(self):
                self.reply(200)

            def reply(self, code: int, body: bytes = b"") -> None:
                self.send_response(code)
                self.send_header("Content-Type", "text/event-stream" if body else "application/json")
                self.send_header("Mcp-Session-Id", SESSION_ID)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args):
                pass

        self._server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self._server.daemon_threads = True
        self.url = f"http://127.0.0.1:{self._server.server_address[1]}/mcp/"
        self._thread = threading.Thread(target=self._server.serve_forever, name="stub-mcp", daemon=True)
        self._thread.start()
        return self

    def __exit__(self, *exc_info) -> None:
        if self._server is not None:
            self._server.shutdown()
            self._server.server_close()
        if self._thread is not None:
            self._thread.join(5)
