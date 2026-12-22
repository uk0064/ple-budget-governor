"""Runs one task against a harness the way the competition evaluator does, and writes what happened.

    uv run python -m devtools.fake_eval --task-dir DIR --instruction TEXT [--serve CMD] [--env-file FILE]

The task folder is copied to <out>/workdir first, so the original is never changed. The run leaves
<out>/transcript.jsonl, <out>/serve.log and <out>/summary.json. The exit code is 0 when the harness
finished with `done`, 1 otherwise, and 2 when the run is refused before it starts.
"""

import argparse
import asyncio
import contextlib
import json
import os
import shlex
import shutil
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

from devtools.fake_eval.launch import ServeStartError, free_port, launch_serve, read_env_file, stop_serve
from devtools.fake_eval.mcp_stub import StubMCPServer
from devtools.fake_eval.sandbox import LocalSandbox
from devtools.fake_eval.session import run_task
from ple.pricing import cost_summary
from ple.replay import DIVERGENCE_MARKER

DESCRIPTION = "Runs one task against a harness the way the competition evaluator does."
DEFAULT_TIMEOUT_SEC = 21600
LOGS_IN_SUMMARY = 50
HOST_EXEC_REFUSAL = (
    "fake_eval: refusing to let a live model run commands on this machine. "
    "Use --sandbox docker, replay a cassette (PLE_CASSETTE with PLE_CASSETTE_MODE=replay), "
    "or pass --allow-host-exec for a harness you trust."
)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="python -m devtools.fake_eval", description=DESCRIPTION)
    parser.add_argument("--task-dir", type=Path, required=True, help="folder copied into the sandbox as the workdir")
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--instruction", help="the task instruction text")
    source.add_argument("--instruction-file", type=Path, help="a file holding the task instruction")
    parser.add_argument("--serve", default="{python} serve.py", help="serve command; {python} is this interpreter")
    parser.add_argument("--env-file", type=Path, help="KEY=VALUE lines added to serve's environment")
    parser.add_argument("--timeout-sec", type=int, default=DEFAULT_TIMEOUT_SEC, help="the agent's time limit")
    parser.add_argument("--sandbox", choices=("local", "docker"), default="local")
    parser.add_argument("--image", help="docker sandbox image, such as a task's own image (default python:3.12-slim)")
    parser.add_argument("--workdir", help="docker sandbox path the task folder is mounted at (default /app)")
    parser.add_argument("--allow-host-exec", action="store_true", help="allow a live model on the local sandbox")
    parser.add_argument("--mcp-stub", action="store_true", help="give the task a stub project app over MCP")
    parser.add_argument("--out", type=Path, help="run folder (default runs/fake/<UTC time>)")
    return parser.parse_args(argv)


def usd_text(cost: dict) -> str:
    if cost["usd"] is None:
        return "cost unknown (no price for " + ", ".join(repr(m) for m in cost["unpriced_models"]) + ")"
    return f"${cost['usd']:.4f}"


def replays_model(env: dict[str, str]) -> bool:
    """True when serve's model calls come from a cassette, so no live model is involved."""
    return bool(env.get("PLE_CASSETTE")) and (env.get("PLE_CASSETTE_MODE") or "replay").startswith("replay")


def make_sandbox(kind: str, root: Path, mcp_servers: list[dict], image: str | None = None, workdir: str | None = None):
    if kind == "docker":
        from devtools.fake_eval.docker_sandbox import DockerSandbox

        options = {k: v for k, v in (("image", image), ("workdir", workdir)) if v}
        return DockerSandbox(root, mcp_servers=mcp_servers, **options)
    return LocalSandbox(root, mcp_servers=mcp_servers)


async def run_once(args, env, instruction, out, workdir, mcp_servers):
    """Starts the sandbox and serve, runs the task, and stops both; returns (None, t) if serve never starts."""
    sandbox = make_sandbox(args.sandbox, workdir, mcp_servers, args.image, args.workdir)
    port = free_port()
    env["PORT"] = str(port)
    command = args.serve.replace("{python}", shlex.quote(sys.executable))
    started = time.monotonic()
    if hasattr(sandbox, "start"):
        await sandbox.start()
    try:
        try:
            proc = await launch_serve(command, env, port, log_path=out / "serve.log")
        except ServeStartError as exc:
            print(f"fake_eval: {exc}", file=sys.stderr)
            summary = {"ended_by": "serve_start_failed", "error": str(exc), "wall_sec": time.monotonic() - started}
            (out / "summary.json").write_text(json.dumps(summary, indent=2))
            return None, started
        try:
            result = await run_task(
                f"ws://127.0.0.1:{port}",
                instruction,
                sandbox,
                agent_timeout_sec=args.timeout_sec,
                transcript=out / "transcript.jsonl",
                mcp_servers=mcp_servers,
            )
        finally:
            await stop_serve(proc)
    finally:
        if hasattr(sandbox, "stop"):
            await sandbox.stop()
    return result, started


async def run(args: argparse.Namespace) -> int:
    env = dict(os.environ)
    if args.env_file:
        env.update(read_env_file(args.env_file))
    if args.sandbox == "local" and (args.image or args.workdir):
        print("fake_eval: --image and --workdir apply to --sandbox docker only", file=sys.stderr)
        return 2
    if args.sandbox == "local" and not args.allow_host_exec and not replays_model(env):
        print(HOST_EXEC_REFUSAL, file=sys.stderr)
        return 2
    instruction = args.instruction if args.instruction is not None else args.instruction_file.read_text()

    out = args.out or Path("runs/fake") / datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    workdir = out / "workdir"
    if workdir.exists():
        print(f"fake_eval: {workdir} already exists; choose a new --out", file=sys.stderr)
        return 2
    out.mkdir(parents=True, exist_ok=True)
    shutil.copytree(args.task_dir, workdir)

    with contextlib.ExitStack() as stack:
        app = stack.enter_context(StubMCPServer()) if args.mcp_stub else None
        mcp_servers = [app.descriptor()] if app else []
        result, started = await run_once(args, env, instruction, out, workdir, mcp_servers)
        if result is None:
            return 1

        cost = cost_summary(result.usage)
        summary = {
            "ended_by": result.ended_by,
            "cancelled": result.cancelled,
            "final_message": result.final_message,
            "requests": result.requests,
            "malformed": result.malformed,
            "wall_sec": round(time.monotonic() - started, 3),
            "cost": cost,
            "logs": result.logs[-LOGS_IN_SUMMARY:],
        }
        if replays_model(env):
            # Lenient replay serves a recorded call even when the request differs; count how often it did.
            log = (out / "serve.log").read_text(errors="replace")
            summary["replay_divergences"] = log.count(DIVERGENCE_MARKER)
        if app:
            summary["mcp"] = {"methods": list(app.methods), "actions": list(app.actions)}
        (out / "summary.json").write_text(json.dumps(summary, indent=2))
        print(
            f"{result.ended_by}: {usd_text(cost)} over {cost['calls']} model calls, {summary['wall_sec']:.1f} s -> {out}"
        )
        return 0 if result.ended_by == "done" else 1


def main(argv: list[str] | None = None) -> int:
    return asyncio.run(run(parse_args(argv)))


if __name__ == "__main__":
    sys.exit(main())
