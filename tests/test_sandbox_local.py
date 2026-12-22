"""LocalSandbox: carries out evaluator requests in a local folder."""

import asyncio
import base64
import os
import time

import pytest

from devtools.fake_eval.sandbox import LocalSandbox


@pytest.fixture
def sb(tmp_path):
    return LocalSandbox(tmp_path)


async def test_exec_combines_streams_in_workdir(sb):
    r = await sb.exec("pwd; echo err >&2", 10)
    assert r["exit_code"] == 0 and sb.workdir in r["output"] and "err" in r["output"]


async def test_exec_timeout(sb):
    t = time.monotonic()
    r = await sb.exec("sleep 5", 1)
    assert r == {"exit_code": 124, "output": r["output"], "truncated": False, "timed_out": True}
    assert time.monotonic() - t < 3


async def test_exec_truncates_keeping_head_and_tail(sb):
    r = await sb.exec("python3 -c \"print('a'*150000 + 'b'*150000)\"", 10)
    assert r["truncated"] and len(r["output"].encode()) <= 100_000 + 64
    assert r["output"].startswith("a") and r["output"].rstrip().endswith("b")


async def test_exec_binary_output_is_replaced_not_raised(sb):
    r = await sb.exec("head -c 2000 /dev/urandom", 10)
    assert isinstance(r["output"], str)


async def test_write_append_read(sb):
    assert (await sb.write_file("a/b.txt", b"x", False))["ok"]
    assert (await sb.write_file("a/b.txt", b"y", True))["size"] == 2
    r = await sb.read_file("a/b.txt")
    assert base64.b64decode(r["content_b64"]) == b"xy" and r["truncated"] is False


async def test_read_errors(sb, tmp_path):
    (tmp_path / "d").mkdir()
    assert (await sb.read_file("missing.txt"))["ok"] is False
    assert (await sb.read_file("d"))["ok"] is False


async def test_read_caps_at_10_mb(sb, tmp_path):
    (tmp_path / "big.bin").write_bytes(b"0" * 10_000_005)
    r = await sb.read_file("big.bin")
    assert r["truncated"] and len(base64.b64decode(r["content_b64"])) == 10_000_000 and r["size"] == 10_000_005


async def test_paths_outside_sandbox_refused(sb):
    assert (await sb.read_file("/etc/hosts"))["ok"] is False
    assert (await sb.write_file("../escape.txt", b"x", False))["ok"] is False


async def test_command_longer_than_argv_limit_runs(sb):
    r = await sb.exec("true " + "x" * 300_000 + "; echo ok", 10)
    assert r["exit_code"] == 0 and r["output"].strip() == "ok"


async def test_http_has_no_mcp_servers(sb):
    assert (await sb.http("POST", "http://127.0.0.1:8000/mcp/", {}, b"", 5))["ok"] is False


async def test_cancelled_exec_kills_its_processes(sb, tmp_path):
    task = asyncio.create_task(sb.exec("echo $$ > pid; sleep 30", 60))
    for _ in range(100):
        if (tmp_path / "pid").exists() and (tmp_path / "pid").read_text().strip():
            break
        await asyncio.sleep(0.05)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    pid = int((tmp_path / "pid").read_text())
    await asyncio.sleep(0.2)
    with pytest.raises(ProcessLookupError):
        os.kill(pid, 0)
