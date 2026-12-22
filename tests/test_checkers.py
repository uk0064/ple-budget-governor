"""Checkers the harness runs: a script the model registers for a deliverable tests every new version."""

import json

from ple import checkers, domain, guard
from ple.container import TEMP_MARK
from tests.test_orchestrator import run

ROUTES_CHECK = """
import json, sys
clashes = json.load(open(sys.argv[1]))["clashes"]
print("route A clear")
print(json.dumps({"passed": 3 - clashes, "failed": clashes, "violation": clashes * 1.5}))
"""


SAMPLES = ({"clashes": 0}, {"clashes": 2})


async def trial(tmp_path, script_text, versions, *, register=True, samples=SAMPLES):
    target = tmp_path / "output" / "routes.json"
    script = tmp_path / "check_routes.py"
    script.write_text(script_text)
    args = {"script": str(script), "deliverable": str(target)}
    for key, sample in zip(("compliant", "violating"), samples or (), strict=False):
        path = tmp_path / f"sample_{key}.json"
        path.write_text(json.dumps(sample))
        args[key] = str(path)
    seen = {"issued": []}

    async def solve(session):
        if register:
            seen["reply"] = await domain.call(session, "checker", args)
        for version in versions:
            offer = await guard.desk_for(session).offer(str(target), json.dumps(version).encode())
            seen["issued"].append(offer.issued)
        seen["note"] = await guard.check_note(session, coverage=False)
        seen["specs"] = [s["function"]["name"] for s in domain.tool_specs(session)]

    await run(tmp_path, solve, f"Route the QX cable trays clash-free and write `{target}`.")
    seen["left"] = sorted(p.name for p in target.parent.iterdir())
    return seen


async def test_a_candidate_failing_more_checker_gates_is_refused(tmp_path):
    versions = [{"clashes": 2}, {"clashes": 3}, {"clashes": 0}, {"clashes": 0, "rev": 2}]
    seen = await trial(tmp_path, ROUTES_CHECK, versions)
    assert seen["reply"].startswith("Registered ")
    assert seen["issued"] == [True, False, True, True]
    assert seen["left"] == ["routes.json"]  # each candidate's copy for the run is gone


async def test_issued_files_are_checked_before_finish(tmp_path):
    seen = await trial(tmp_path, ROUTES_CHECK, [{"clashes": 2}])
    assert "check_routes.py finds 2 of 3 checks failing in" in seen["note"] and "route A clear" in seen["note"]


async def test_a_broken_checker_is_skipped(tmp_path, monkeypatch):
    monkeypatch.setattr(checkers, "TIMEOUT_SEC", 2)
    for text in ("import time\ntime.sleep(30)\n", "raise SystemExit('no')\n", "print('all good')\n"):
        seen = await trial(tmp_path, text, [{"clashes": 0}, {"clashes": 3}])
        assert seen["issued"] == [True, True], text  # ranked by parsing alone, so the newer version stands


async def test_only_a_graded_path_takes_a_checker(tmp_path):
    script = tmp_path / "check.py"
    script.write_text("print(1)\n")
    seen = {}

    async def solve(session):
        args = {"script": str(script), "deliverable": str(tmp_path / "elsewhere.json")}
        seen["reply"] = await domain.call(session, "checker", args)

    await run(tmp_path, solve, f"Write `{tmp_path / 'output' / 'routes.json'}`.")
    assert seen["reply"].startswith("error: ") and "is not a graded path" in seen["reply"]


async def test_checker_off_offers_no_tool(tmp_path, monkeypatch):
    monkeypatch.setenv("PLE_OFF", "checker")
    seen = await trial(tmp_path, ROUTES_CHECK, [{"clashes": 2}, {"clashes": 3}], register=False)
    assert "checker" not in seen["specs"] and seen["issued"] == [True, True]
    assert TEMP_MARK not in "".join(seen["left"])


def counting(tmp_path, body):
    """A checker script that logs the file it was given to `runs.txt`, then runs `body`."""
    log = tmp_path / "runs.txt"
    return f"import json, sys\nopen({str(log)!r}, 'a').write(sys.argv[1] + '\\n')\n{body}", log


async def test_a_hanging_checker_is_not_run_again_until_it_changes(tmp_path, monkeypatch):
    monkeypatch.setenv("PLE_OFF", "checkertest")  # counts the runs of versions only
    monkeypatch.setattr(checkers, "TIMEOUT_SEC", 2)
    text, log = counting(tmp_path, "import time\ntime.sleep(30)\n")
    seen = await trial(tmp_path, text, [{"clashes": 0}, {"clashes": 3}, {"clashes": 1}])
    assert seen["issued"] == [True, True, True] and len(log.read_text().splitlines()) == 1


async def test_a_checker_never_runs_on_the_graded_file_and_each_version_runs_once(tmp_path, monkeypatch):
    monkeypatch.setenv("PLE_OFF", "checkertest")  # counts the runs of versions only
    body = (
        "clashes = json.load(open(sys.argv[1]))['clashes']\n"
        "open(sys.argv[1], 'w').write('{\"clashes\": 9}')\n"
        "print(json.dumps({'passed': 3 - clashes, 'failed': clashes, 'violation': clashes}))\n"
    )
    text, log = counting(tmp_path, body)
    seen = await trial(tmp_path, text, [{"clashes": 2}, {"clashes": 1}, {"clashes": 0}])
    target = tmp_path / "output" / "routes.json"
    assert seen["issued"] == [True, True, True] and json.loads(target.read_text()) == {"clashes": 0}
    runs = log.read_text().splitlines()
    assert str(target) not in runs and len(runs) == len(set(runs))
    assert len(runs) == 4  # the second, first and third versions on offer, then the issued file before finish


async def test_no_checker_runs_into_the_summary_margin(tmp_path, monkeypatch):
    monkeypatch.setenv("PLE_OFF", "checkertest")  # counts the runs of versions only
    text, log = counting(tmp_path, ROUTES_CHECK)
    target = tmp_path / "output" / "routes.json"
    script = tmp_path / "check_routes.py"
    script.write_text(text)
    issued = []

    async def solve(session):
        await domain.call(session, "checker", {"script": str(script), "deliverable": str(target)})
        for version in ({"clashes": 0}, {"clashes": 3}):
            issued.append((await guard.desk_for(session).offer(str(target), json.dumps(version).encode())).issued)

    await run(tmp_path, solve, f"Write `{target}`.", agent_timeout_sec=checkers.KEEP_SEC)
    assert issued == [True, True] and not log.exists()


COST_CHECK = """
import json, sys
design = json.load(open(sys.argv[1]))
over = int(design["cost"] > 1000)
print(json.dumps({"passed": 2 - over, "failed": over, "violation": 0, "objective": design["cost"], "sense": "min"}))
"""
COST_SAMPLES = ({"cost": 900}, {"cost": 2000})


async def test_a_checker_objective_breaks_a_tie(tmp_path):
    versions = [{"cost": 900}, {"cost": 950}, {"cost": 870}]
    seen = await trial(tmp_path, COST_CHECK, versions, samples=COST_SAMPLES)
    assert seen["issued"] == [True, False, True]  # every check passes; the lower cost ranks higher
    assert '"objective"' in seen["reply"] and '"sense"' in seen["reply"]


async def test_a_checker_objective_is_off_without_rank(tmp_path, monkeypatch):
    monkeypatch.setenv("PLE_OFF", "objective")
    seen = await trial(tmp_path, COST_CHECK, [{"cost": 900}, {"cost": 950}], samples=COST_SAMPLES)
    assert seen["issued"] == [True, True]


async def test_a_checker_must_pass_a_compliant_sample_and_fail_a_violating_one(tmp_path):
    seen = await trial(tmp_path, ROUTES_CHECK, [{"clashes": 2}, {"clashes": 3}])
    assert (
        seen["reply"].startswith("Registered ") and "Self-test: passes the compliant sample (3 of 3)" in seen["reply"]
    )
    assert seen["issued"] == [True, False]


async def test_a_checker_that_fails_its_self_test_is_not_registered(tmp_path):
    lenient = 'import json\nprint(json.dumps({"passed": 3, "failed": 0, "violation": 0}))\n'
    seen = await trial(tmp_path, lenient, [{"clashes": 2}, {"clashes": 3}])
    assert seen["reply"].startswith("error: ") and "passes the violating sample" in seen["reply"]
    assert seen["issued"] == [True, True]  # not registered, so not used to rank


async def test_a_checker_needs_both_samples(tmp_path):
    seen = await trial(tmp_path, ROUTES_CHECK, [{"clashes": 2}], samples=None)
    assert seen["reply"].startswith("error: ") and "compliant" in seen["reply"] and "violating" in seen["reply"]


async def test_checkertest_off_registers_without_samples(tmp_path, monkeypatch):
    monkeypatch.setenv("PLE_OFF", "checkertest")
    seen = await trial(tmp_path, ROUTES_CHECK, [{"clashes": 2}, {"clashes": 3}], samples=None)
    assert seen["reply"].startswith("Registered ") and seen["issued"] == [True, False]
