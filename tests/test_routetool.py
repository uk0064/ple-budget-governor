"""The route tool: the routing solver runs in a serve worker, not in the task container."""

import json

from ple import domain
from tests.test_orchestrator import run

PROBLEM = {
    "requests": [
        {"name": "CHW-1", "start": [0, 0, 0], "goal": [6, 0, 0]},
        {"name": "CHW-2", "start": [0, 3, 0], "goal": [6, 3, 0]},
    ],
    "obstacles": {"column C2": [2, -1, -1, 3, 1, 1]},
    "step": 1.0,
    "separation": 1.0,
}


async def routed(tmp_path, args, text="Route the QX chilled-water pipes clash-free and write `{target}`."):
    target, seen = tmp_path / "output" / "routes.json", {}

    async def solve(session):
        seen["names"] = [s["function"]["name"] for s in domain.tool_specs(session)]
        if "route" in seen["names"]:
            seen["reply"] = await domain.call(session, "route", args)

    await run(tmp_path, solve, text.format(target=target))
    return seen


async def test_route_tool_solves_in_a_worker(tmp_path):
    seen = await routed(tmp_path, PROBLEM)
    reply = seen["reply"]
    assert "CHW-1: found, length 8, 2 bends" in reply and "CHW-2: found, length 6, 0 bends" in reply
    assert "[[0, 0, 0]," in reply  # the corner points


async def test_the_routes_can_be_saved_for_a_script(tmp_path):
    saved = tmp_path / "work" / "routes_raw.json"
    seen = await routed(tmp_path, {**PROBLEM, "save_to": str(saved)})
    assert f"saved to {saved}" in seen["reply"]
    assert sorted(json.loads(saved.read_text())["routes"]) == ["CHW-1", "CHW-2"]


async def test_a_bad_problem_names_the_problem(tmp_path):
    seen = await routed(tmp_path, {"requests": [{"name": "X", "start": [0, 0]}]})
    assert seen["reply"].startswith("error:") and "start" in seen["reply"]


async def test_no_route_tool_for_a_task_without_routing(tmp_path):
    seen = await routed(tmp_path, PROBLEM, text="Size the QX feeders and write `output/sizes.csv`.")
    assert "route" not in seen["names"]


async def test_serveroute_off(tmp_path, monkeypatch):
    monkeypatch.setenv("PLE_OFF", "serveroute")
    seen = await routed(tmp_path, PROBLEM)
    assert "route" not in seen["names"]


async def test_the_serve_side_solver_writes_no_log_beside_the_package(tmp_path):
    from pathlib import Path

    import toolbelt

    log = Path(toolbelt.__file__).parent / "solvers.jsonl"
    log.unlink(missing_ok=True)
    await routed(tmp_path, PROBLEM)
    assert not log.exists()
