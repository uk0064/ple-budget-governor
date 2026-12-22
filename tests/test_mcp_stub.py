"""A stub project app over MCP, reached through the sandbox's http requests."""

import json

import taskbridge
from devtools.fake_eval.mcp_stub import StubMCPServer
from devtools.fake_eval.sandbox import LocalSandbox
from devtools.fake_eval.session import run_task
from tests.helpers import stub_harness


async def run_with_app(tmp_path, app, handler):
    servers = [app.descriptor()]
    async with stub_harness(handler) as url:
        return await run_task(
            url, "t", LocalSandbox(tmp_path, mcp_servers=servers), agent_timeout_sec=60, mcp_servers=servers
        )


async def test_harness_calls_stub_tool_through_the_sandbox(tmp_path):
    with StubMCPServer(word="MCP-TEST") as app:

        async def h(s):
            client = taskbridge.MCPClient(s, app.url)
            await client.initialize()
            result = await client.call_tool("secret_word", {})
            await s.write_file("mcp.txt", json.dumps(result))
            return "done"

        r = await run_with_app(tmp_path, app, h)
    assert r.ended_by == "done" and "MCP-TEST" in (tmp_path / "mcp.txt").read_text()
    assert "tools/call" in app.methods


async def test_recorded_action_is_visible_to_the_test(tmp_path):
    action = {"to": "pm@example.com", "subject": "RFI 12"}
    with StubMCPServer() as app:

        async def h(s):
            client = taskbridge.MCPClient(s, app.url)
            await client.initialize()
            await client.call_tool("record_action", action)
            return "sent"

        r = await run_with_app(tmp_path, app, h)
    assert r.ended_by == "done" and app.actions == [action]


async def test_http_to_unlisted_url_is_refused_and_counted(tmp_path):
    async def h(s):
        await s.send({"type": "http", "id": "x", "method": "POST", "url": "http://127.0.0.1:9/mcp/"})
        return "done"

    async with stub_harness(h) as url:
        r = await run_task(url, "t", LocalSandbox(tmp_path), agent_timeout_sec=60)
    assert r.malformed == 1
