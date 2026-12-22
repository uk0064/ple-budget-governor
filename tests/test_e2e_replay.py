"""The sample harness, run as a subprocess, completes a task from a replayed model."""

import asyncio
import os
import sys
import time

import pytest

from devtools.fake_eval.mcp_stub import StubMCPServer
from devtools.fake_eval.sandbox import LocalSandbox
from devtools.fake_eval.session import run_task
from ple.pricing import call_cost, cost_summary
from tests.helpers import free_port
from tests.sse import chat_sse, write_cassette


async def start_serve(env: dict, timeout_sec: float = 60) -> tuple[asyncio.subprocess.Process, float]:
    t = time.monotonic()
    proc = await asyncio.create_subprocess_exec(
        sys.executable, "serve.py", env=env, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT
    )
    while True:
        line = await asyncio.wait_for(proc.stdout.readline(), timeout_sec)
        if not line:
            raise RuntimeError(f"serve exited with {await proc.wait()} before listening")
        if b"listening on" in line:
            return proc, time.monotonic() - t


async def test_sample_harness_completes_task_from_replay(tmp_path):
    root = tmp_path / "work"
    root.mkdir()
    cassette = tmp_path / "c.jsonl"
    write_cassette(
        cassette,
        [
            chat_sse(tool_call=("write_file", {"path": "out/hello.txt", "content": "hi"})),
            chat_sse(text="Wrote out/hello.txt."),
        ],
    )
    port = free_port()
    env = {
        **os.environ,
        "PORT": str(port),
        "MODEL_BASE_URL": "http://replay.invalid/v1",
        "MODEL_API_KEY": "test",
        "MODEL_NAME": "gemini-4-neon",
        "PLE_CASSETTE": str(cassette),
        "PLE_CASSETTE_MODE": "replay",
    }
    proc, bind_sec = await start_serve(env)
    try:
        r = await run_task(
            f"ws://127.0.0.1:{port}", "Write hi to out/hello.txt", LocalSandbox(root), agent_timeout_sec=300
        )
    finally:
        proc.terminate()
        await proc.wait()
    assert bind_sec < 10  # the evaluator allows 120 s; heavy imports must stay lazy
    assert r.ended_by == "done" and "hello.txt" in r.final_message, r
    assert (root / "out/hello.txt").read_text() == "hi"
    assert [u["model"] for u in r.usage] == ["gemini-4-neon"] * 2
    assert cost_summary(r.usage)["usd"] == pytest.approx(2 * call_cost("gemini-4-neon", 100, 20, 0))


async def test_sample_harness_connects_to_stub_app(tmp_path):
    root = tmp_path / "work"
    root.mkdir()
    cassette = tmp_path / "c.jsonl"
    write_cassette(cassette, [chat_sse(text="Nothing to do.")])
    port = free_port()
    env = {
        **os.environ,
        "PORT": str(port),
        "MODEL_BASE_URL": "http://replay.invalid/v1",
        "MODEL_API_KEY": "test",
        "MODEL_NAME": "gemini-4-neon",
        "PLE_CASSETTE": str(cassette),
        "PLE_CASSETTE_MODE": "replay",
    }
    with StubMCPServer() as app:
        servers = [app.descriptor()]
        proc, _ = await start_serve(env)
        try:
            r = await run_task(
                f"ws://127.0.0.1:{port}",
                "Check the project app.",
                LocalSandbox(root, mcp_servers=servers),
                agent_timeout_sec=300,
                mcp_servers=servers,
            )
        finally:
            proc.terminate()
            await proc.wait()
    assert r.ended_by == "done", r
    assert "tools/list" in app.methods
