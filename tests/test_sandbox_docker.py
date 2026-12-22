"""DockerSandbox: carries out evaluator requests in a throwaway container with the task folder mounted."""

import asyncio
import base64
import shutil
import subprocess
import time

import pytest

from devtools.fake_eval.docker_sandbox import DockerSandbox
from ple import safekeep
from ple.workers import Workers
from tests.container import SandboxContainer


def docker_running() -> bool:
    if shutil.which("docker") is None:
        return False
    return subprocess.run(["docker", "info"], capture_output=True, check=False).returncode == 0


pytestmark = [pytest.mark.docker, pytest.mark.skipif(not docker_running(), reason="Docker is not running")]


@pytest.fixture
async def sb(tmp_path):
    sandbox = DockerSandbox(tmp_path)
    await sandbox.start()
    yield sandbox
    await sandbox.stop()


async def test_exec_combines_streams_in_workdir(sb):
    r = await sb.exec("pwd; echo err >&2", 10)
    assert r["exit_code"] == 0 and r["output"].splitlines()[0] == "/app" and "err" in r["output"]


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


async def test_write_append_read(sb, tmp_path):
    assert (await sb.write_file("a/b.txt", b"x", False))["ok"]
    assert (await sb.write_file("/app/a/b.txt", b"y", True))["size"] == 2
    r = await sb.read_file("a/b.txt")
    assert base64.b64decode(r["content_b64"]) == b"xy" and r["truncated"] is False
    assert (tmp_path / "a/b.txt").read_bytes() == b"xy"


async def test_read_errors(sb, tmp_path):
    (tmp_path / "d").mkdir()
    assert (await sb.read_file("missing.txt"))["ok"] is False
    assert (await sb.read_file("d"))["ok"] is False
    assert (await sb.read_file("/nonexistent/file"))["ok"] is False
    assert (await sb.read_file("/etc"))["ok"] is False


async def test_read_caps_at_10_mb(sb, tmp_path):
    (tmp_path / "big.bin").write_bytes(b"0" * 10_000_005)
    r = await sb.read_file("big.bin")
    assert r["truncated"] and len(base64.b64decode(r["content_b64"])) == 10_000_000 and r["size"] == 10_000_005


async def test_paths_outside_workdir_are_inside_the_container(sb, tmp_path):
    r = await sb.read_file("/etc/hostname")
    assert r["ok"] and base64.b64decode(r["content_b64"]).strip()
    assert (await sb.write_file("/tmp/deep/x.bin", b"\x00\xff", False)) == {"ok": True, "size": 2}
    assert (await sb.write_file("../escape.txt", b"x", False))["ok"]  # /escape.txt in the container
    assert base64.b64decode((await sb.read_file("/tmp/deep/x.bin"))["content_b64"]) == b"\x00\xff"
    assert not (tmp_path.parent / "escape.txt").exists()


async def test_command_longer_than_argv_limit_runs(sb):
    r = await sb.exec("true " + "x" * 300_000 + "; echo ok", 10)
    assert r["exit_code"] == 0 and r["output"].strip() == "ok"


async def test_http_has_no_mcp_servers(sb):
    assert (await sb.http("POST", "http://127.0.0.1:8000/mcp/", {}, b"", 5))["ok"] is False


async def test_container_has_no_network(sb):
    r = await sb.exec(
        "python3 -c 'import urllib.request; urllib.request.urlopen(\"http://example.com\", timeout=3)'", 10
    )
    assert r["exit_code"] != 0


async def test_exec_keeps_stdout_and_stderr_in_order(sb):
    r = await sb.exec("for i in $(seq 1 200); do echo o$i; echo e$i >&2; done", 10)
    expected = [line for i in range(1, 201) for line in (f"o{i}", f"e{i}")]
    assert r["output"].split() == expected


async def test_file_requests_follow_symlinks_as_the_container_does(sb, tmp_path):
    # A symlink naming a host path means nothing inside the container. A file request through it must not
    # reach that host path: if requests did host file I/O, the model could swap a folder for such a link
    # between a host check and a host open, and escape the mount.
    real = tmp_path.resolve() / "real"
    real.mkdir()
    await sb.exec(f"ln -s {real} d", 10)
    await sb.write_file("d/x.txt", b"x", False)
    assert not (real / "x.txt").exists()


async def test_file_requests_cap_output_from_replaced_container_tools(sb, tmp_path):
    # The model runs as root in the container and can replace the tools file requests rely on.
    (tmp_path / "f.txt").write_text("data")
    await sb.exec("printf '#!/bin/sh\\nexec yes\\n' > /usr/bin/head && chmod +x /usr/bin/head", 10)
    r = await asyncio.wait_for(sb.read_file("f.txt"), 30)
    assert r["ok"] is False


async def test_container_has_task_resource_limits(sb):
    probe = (
        "python3 -c \"import resource; print(open('/sys/fs/cgroup/memory.max').read().strip()); "
        "print(open('/sys/fs/cgroup/cpu.max').read().strip()); "
        "print(open('/sys/fs/cgroup/pids.max').read().strip()); "
        'print(resource.getrlimit(resource.RLIMIT_FSIZE)[0])"'
    )
    memory, cpu, pids, fsize = (await sb.exec(probe, 10))["output"].split("\n")[:4]
    assert memory == str(4 << 30)
    assert cpu.split() == ["200000", "100000"]
    assert int(pids) >= 4096
    assert int(fsize) == 8 << 30


async def test_workdir_growth_past_the_limit_stops_the_sandbox(tmp_path):
    sandbox = DockerSandbox(tmp_path, max_workdir_growth_bytes=1_000_000, watch_interval_sec=0.2)
    await sandbox.start()
    try:
        await sandbox.exec("head -c 2000000 /dev/zero > big.bin", 10)
        for _ in range(50):
            r = await sandbox.exec("echo still running", 10)
            if r["exit_code"] != 0:
                break
            await asyncio.sleep(0.1)
        assert r["exit_code"] != 0 and "grew" in r["output"]
        assert (await sandbox.read_file("big.bin"))["ok"] is False
    finally:
        await sandbox.stop()


async def test_a_command_running_when_the_sandbox_is_stopped_says_why(tmp_path):
    sandbox = DockerSandbox(tmp_path, max_workdir_growth_bytes=1_000_000, watch_interval_sec=0.2)
    await sandbox.start()
    try:
        running = asyncio.create_task(sandbox.exec("sleep 20", 30))
        await asyncio.sleep(0.5)
        (tmp_path / "big.bin").write_bytes(b"\0" * 2_000_000)
        r = await asyncio.wait_for(running, 15)
        assert r["exit_code"] != 0 and "grew" in r["output"]
    finally:
        await sandbox.stop()


async def test_the_container_commands_work_with_gnu_tools(sb, tmp_path):
    """The other container tests run on the local shell; a task container has GNU find and stat."""
    from ple import probe as survey
    from ple.container import files_in, probe

    class InSandbox:
        async def exec(self, command, timeout_sec=120):
            return await sb.exec(command, timeout_sec)

    (tmp_path / "pack").mkdir()
    (tmp_path / "pack" / "sheet.csv").write_bytes(b"a\n1\n")
    (tmp_path / "pack" / "empty.txt").write_bytes(b"")
    held = await files_in(InSandbox(), "/app/pack")
    assert [line.split(" ", 2)[::2] for line in held] == [["4", "/app/pack/sheet.csv"]]
    assert await files_in(InSandbox(), "/app/nope") == frozenset()
    info = await probe(InSandbox(), "/app/pack/sheet.csv")
    assert (info.kind, info.size) == ("file", 4)
    found = await survey.run(InSandbox(), "/app")
    assert ("pack/sheet.csv", 4) in found.files


@pytest.mark.parametrize("finished", [True, False])
async def test_deliverables_are_copied_and_put_back(sb, tmp_path, finished):
    box = SandboxContainer(tmp_path, sb)
    await sb.exec(
        "mkdir -p out/annex 'out/two words' && echo '{\"a\": 1}' > out/r.json && seq 999 > out/annex/n.txt", 10
    )
    await sb.exec("echo one > 'out/two words/a b.txt' && echo '{}' > alone.json", 10)
    kept = await safekeep.keep(box, ["/app/out", "/app/alone.json", "/app/none.md"])
    assert sorted(kept) == ["/app/alone.json", "/app/out"]
    await sb.exec("rm -r 'out/two words' alone.json; printf '{' > out/r.json; seq 9 > out/annex/n.txt", 10)
    back = {
        put.path: put.why
        async for put in safekeep.put_back(box, kept, Workers(), finished=finished, limit_sec=60)
        if put.done
    }
    cut = {} if finished else {"/app/out/two words/a b.txt": "missing", "/app/out/annex/n.txt": "cut short"}
    assert back.pop("/app/out/r.json") == ("unreadable" if finished else "cut short")
    assert back == {"/app/alone.json": "missing", **cut}
    assert (await box.read_file("/app/out/r.json")).strip() == b'{"a": 1}'
    await sb.exec("rm -r out && echo x > out", 10)  # a whole folder goes, and a file stands in its place
    again = [put async for put in safekeep.put_back(box, kept, Workers(), finished=finished, limit_sec=60)]
    assert ("/app/out", "missing", True, 1) in again
    assert (await sb.exec("find out -type f | LC_ALL=C sort", 10))["output"].split("\n")[:3] == [
        "out/annex/n.txt",
        "out/r.json",
        "out/two words/a b.txt",
    ]
    await safekeep.drop(box, kept)
    assert (await sb.exec(f"ls {safekeep.KEEP_DIR}", 10))["output"].strip() == ""
