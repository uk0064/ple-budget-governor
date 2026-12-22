"""The fake-evaluator command line: one task, one harness, a summary on disk."""

import json
import shlex
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent


def run_cli(*args: str, timeout: float = 60) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-m", "devtools.fake_eval", *args],
        cwd=REPO,
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
    )


def task_dir(tmp_path: Path) -> Path:
    d = tmp_path / "task"
    d.mkdir()
    (d / "in.txt").write_text("input")
    return d


def test_cli_runs_stub_harness(tmp_path):
    stub = tmp_path / "stub_serve.py"
    stub.write_text(
        textwrap.dedent(
            f"""
            import sys
            sys.path.insert(0, {str(REPO)!r})
            import taskbridge

            async def handler(session):
                await session.write_file("out/x.txt", b"x")
                return "wrote out/x.txt"

            taskbridge.run(handler)
            """
        )
    )
    tasks = task_dir(tmp_path)
    out = tmp_path / "run"
    r = run_cli(
        "--task-dir", str(tasks),
        "--instruction", "write out/x.txt",
        "--serve", f"{shlex.quote(sys.executable)} {shlex.quote(str(stub))}",
        "--allow-host-exec",
        "--out", str(out),
    )  # fmt: skip
    assert r.returncode == 0, r.stderr
    assert json.loads((out / "summary.json").read_text())["ended_by"] == "done"
    assert (out / "workdir/out/x.txt").exists()
    assert sorted(p.name for p in tasks.iterdir()) == ["in.txt"]


def test_cli_reports_serve_crash(tmp_path):
    r = run_cli(
        "--task-dir", str(task_dir(tmp_path)),
        "--instruction", "anything",
        "--serve", f"{shlex.quote(sys.executable)} -c 'import nonexistent_module'",
        "--allow-host-exec",
        "--out", str(tmp_path / "run"),
        timeout=30,
    )  # fmt: skip
    assert r.returncode != 0
    assert "nonexistent_module" in r.stderr


def test_cli_refuses_live_model_on_local_sandbox(tmp_path):
    env_file = tmp_path / "live.env"
    env_file.write_text("# a live model\nMODEL_BASE_URL=http://x\n")
    r = run_cli(
        "--task-dir", str(task_dir(tmp_path)),
        "--instruction", "anything",
        "--env-file", str(env_file),
        "--sandbox", "local",
        "--out", str(tmp_path / "run"),
    )  # fmt: skip
    assert r.returncode == 2
    assert "--sandbox docker" in r.stderr


def test_cli_mcp_stub_reaches_the_harness_and_the_summary(tmp_path):
    stub = tmp_path / "stub_serve.py"
    stub.write_text(
        textwrap.dedent(
            f"""
            import sys
            sys.path.insert(0, {str(REPO)!r})
            import taskbridge

            async def handler(session):
                url = session.task["mcp_servers"][0]["url"]
                client = taskbridge.MCPClient(session, url)
                await client.initialize()
                await client.call_tool("record_action", {{"to": "pm", "subject": "RFI"}})
                return "recorded"

            taskbridge.run(handler)
            """
        )
    )
    out = tmp_path / "run"
    r = run_cli(
        "--task-dir", str(task_dir(tmp_path)),
        "--instruction", "record an action",
        "--serve", f"{shlex.quote(sys.executable)} {shlex.quote(str(stub))}",
        "--allow-host-exec",
        "--mcp-stub",
        "--out", str(out),
    )  # fmt: skip
    assert r.returncode == 0, r.stderr
    summary = json.loads((out / "summary.json").read_text())
    assert summary["mcp"]["actions"] == [{"to": "pm", "subject": "RFI"}]
    assert "initialize" in summary["mcp"]["methods"]


def test_cli_writes_summary_when_a_model_has_no_price(tmp_path):
    stub = tmp_path / "stub_serve.py"
    stub.write_text(
        textwrap.dedent(
            f"""
            import sys
            sys.path.insert(0, {str(REPO)!r})
            import taskbridge

            async def handler(session):
                await session.usage("", 10, 5, 0)
                return "done"

            taskbridge.run(handler)
            """
        )
    )
    out = tmp_path / "run"
    r = run_cli(
        "--task-dir", str(task_dir(tmp_path)),
        "--instruction", "anything",
        "--serve", f"{shlex.quote(sys.executable)} {shlex.quote(str(stub))}",
        "--allow-host-exec",
        "--out", str(out),
    )  # fmt: skip
    assert r.returncode == 0, r.stderr
    cost = json.loads((out / "summary.json").read_text())["cost"]
    assert cost["usd"] is None and cost["unpriced_models"] == [""]


def test_cli_replay_passes_the_guard_and_counts_divergences(tmp_path):
    sys.path.insert(0, str(REPO))
    from tests.sse import chat_sse, write_cassette

    cassette = tmp_path / "c.jsonl"
    # A synthetic cassette has no request digests, so every call is served in order as a divergence.
    write_cassette(cassette, [chat_sse(text="Nothing to do.")])
    env_file = tmp_path / "replay.env"
    env_file.write_text(
        "MODEL_NAME=gemini-4-neon\nMODEL_BASE_URL=http://replay.invalid/v1\n"
        f"PLE_CASSETTE={cassette}\nPLE_CASSETTE_MODE=replay\n"
    )
    out = tmp_path / "run"
    r = run_cli(
        "--task-dir", str(task_dir(tmp_path)),
        "--instruction", "anything",
        "--env-file", str(env_file),
        "--out", str(out),
    )  # fmt: skip
    assert r.returncode == 0, r.stderr
    assert json.loads((out / "summary.json").read_text())["replay_divergences"] == 1


def test_cli_image_and_workdir_need_the_docker_sandbox(tmp_path):
    for flag, value in (("--workdir", "/filesystem"), ("--image", "python:3.12-slim-bookworm")):
        r = run_cli(
            "--task-dir", str(task_dir(tmp_path)) if flag == "--workdir" else str(tmp_path / "task"),
            "--instruction", "anything",
            flag, value,
            "--allow-host-exec",
            "--out", str(tmp_path / ("run" + flag)),
        )  # fmt: skip
        assert r.returncode == 2
        assert "--sandbox docker" in r.stderr


@pytest.mark.docker
def test_cli_runs_in_a_given_image_at_a_given_workdir(tmp_path):
    stub = tmp_path / "stub_serve.py"
    stub.write_text(
        textwrap.dedent(
            f"""
            import sys
            sys.path.insert(0, {str(REPO)!r})
            import taskbridge

            async def handler(session):
                where = (await session.exec("pwd; python3 -c 'import sys; print(sys.version_info[:2])'"))["output"]
                await session.write_file(session.workdir + "/out/x.txt", b"x")
                return f"{{session.workdir}}|{{where}}"

            taskbridge.run(handler)
            """
        )
    )
    out = tmp_path / "run"
    r = run_cli(
        "--task-dir", str(task_dir(tmp_path)),
        "--instruction", "anything",
        "--serve", f"{shlex.quote(sys.executable)} {shlex.quote(str(stub))}",
        "--sandbox", "docker",
        "--image", "python:3.12-slim-bookworm",
        "--workdir", "/filesystem",
        "--out", str(out),
        timeout=120,
    )  # fmt: skip
    assert r.returncode == 0, r.stderr
    final = json.loads((out / "summary.json").read_text())["final_message"]
    workdir, where = final.split("|", 1)
    assert workdir == "/filesystem"
    assert where.splitlines()[0] == "/filesystem"
    assert (out / "workdir/out/x.txt").read_bytes() == b"x"
