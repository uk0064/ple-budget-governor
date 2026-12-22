"""The check library uploaded to the task container: each primitive on a passing and a failing case."""

import ast
import json
import math
from pathlib import Path

import pytest

from toolbelt.ple_checks import checks

TOOLBELT = Path(__file__).resolve().parent.parent / "toolbelt"


@pytest.fixture(autouse=True)
def log(tmp_path, monkeypatch):
    path = tmp_path / "checks.jsonl"
    monkeypatch.setattr(checks, "LOG", str(path))
    return path


def lines(path):
    return [json.loads(x) for x in path.read_text().splitlines()] if path.exists() else []


def test_clearance():
    duct, beam = (0, 0, 10, 4, 2, 12), (0, 0, 12.5, 4, 2, 14)
    assert checks.clearance(duct, beam, 0.5)["passed"]
    result = checks.clearance(duct, beam, 1.0, rid="R4")
    assert not result["passed"] and result["margin"] == pytest.approx(-0.5)
    assert result["detail"] == "gap 0.5 against 1 required"


def test_clashes():
    boxes = {"D-1": (0, 0, 0, 2, 2, 2), "P-7": (1, 1, 1, 3, 3, 3), "C-2": (5, 5, 5, 6, 6, 6)}
    result = checks.clashes(boxes)
    assert not result["passed"] and result["detail"] == "1 clash: D-1/P-7"
    assert checks.clashes({"D-1": boxes["D-1"], "C-2": boxes["C-2"]})["passed"]


def test_separation():
    power = [(0, 0, 10), (20, 0, 10)]
    data = [(0, 1, 10), (20, 1, 10)]
    assert not checks.separation(power, data, 1.5)["passed"]
    far = [(0, 2, 10), (20, 2, 10)]
    result = checks.separation(power, far, 1.5)
    assert result["passed"] and result["margin"] == pytest.approx(0.5)


def test_loads_served():
    loads = {"L1": 40, "L2": 30, "L3": 20}
    caps = {"P1": 60, "P2": 50}
    result = checks.loads_served(loads, {"L1": "P1", "L2": "P1", "L3": "P2"}, caps)
    assert not result["passed"] and result["detail"] == "over capacity: P1 70 of 60"
    result = checks.loads_served(loads, {"L1": "P1", "L3": "P2"}, caps)
    assert not result["passed"] and "unassigned: L2" in result["detail"]
    assert checks.loads_served(loads, {"L1": "P1", "L2": "P2", "L3": "P2"}, caps)["passed"]


def test_voltage_drop():
    one = checks.voltage_drop(amps=20, length=100, ohms_per_length=0.0005, volts=120, limit_pct=3)
    assert one["passed"] and one["value"] == pytest.approx(2 * 20 * 100 * 0.0005 / 120 * 100)
    three = checks.voltage_drop(amps=100, length=300, ohms_per_length=0.0005, volts=480, phases=3, limit_pct=3)
    assert three["value"] == pytest.approx(math.sqrt(3) * 100 * 300 * 0.0005 / 480 * 100)
    assert not checks.voltage_drop(amps=50, length=400, ohms_per_length=0.002, volts=120, limit_pct=3)["passed"]


def test_voltage_drop_without_a_limit_gives_no_verdict(log):
    found = checks.voltage_drop(amps=100, length=500, ohms_per_length=0.002, volts=120, rid="R3")
    assert found["passed"] is None and found["unit"] == "%" and "limit" not in found
    assert json.loads(log.read_text().splitlines()[-1])["passed"] is None
    judged = checks.voltage_drop(amps=20, length=100, ohms_per_length=0.0005, volts=120, limit_pct=3, rid="R3")
    assert judged["passed"] is True and judged["limit"] == "<= 3 %"


def test_ampacity():
    table = [["Size", "75C"], ["4", "85"], ["2", "115"], ["1/0", "150"]]
    assert checks.ampacity("2", table, 100, factors=(0.94,))["passed"]
    result = checks.ampacity("4", table, 100)
    assert not result["passed"] and result["detail"] == "4: 85 A from the table, 85 A after factors, 100 A required"
    assert checks.ampacity("3/0", table, 100)["detail"] == "3/0 is not in the table"


def test_reconcile_counts_and_schedule():
    result = checks.reconcile_counts({"AHU": 4, "FCU": 12}, {"AHU": 4, "FCU": 11, "EF": 2})
    assert not result["passed"] and result["detail"] == "EF 0 against 2; FCU 12 against 11"
    assert checks.reconcile_counts({"AHU": 4}, {"AHU": 4})["passed"]
    result = checks.schedule_matches(["AHU-1", "AHU-2", "EF-1"], ["AHU-1", "EF-1", "EF-2"])
    assert not result["passed"] and result["detail"] == "not on the drawings: AHU-2; not in the schedule: EF-2"


def test_lines_logged_with_rid(log):
    checks.clearance((0, 0, 0, 1, 1, 1), (3, 0, 0, 4, 1, 1), 1, rid="R2")
    checks.schedule_matches(["A-1"], ["A-1"])
    logged = lines(log)
    assert [x["check"] for x in logged] == ["clearance", "schedule_matches"]
    assert logged[0]["rid"] == "R2" and logged[0]["passed"] is True and logged[1]["rid"] is None


def test_selftest_is_clean(log):
    assert checks.selftest() == []
    assert lines(log) == []


def test_package_parses_for_python_3_9():
    from ple import toolbelt

    paths = sorted(TOOLBELT.glob("ple_*/*.py"))
    assert {p.parent.name for p in paths} >= {"ple_checks", "ple_solvers"}
    sources = {path.name: path.read_text() for path in paths}
    sources.update({rel: data.decode() for rel, data in toolbelt.files(["ple_checks"]).items()})
    for name, source in sources.items():
        path = Path(name)
        ast.parse(source, feature_version=(3, 9))
        assert "from __future__ import annotations" in source, path.name
        for newer in ("strict=", "pairwise", "isinstance(x, int | float)", "match "):
            assert newer not in source, (path.name, newer)


@pytest.fixture
def built(tmp_path):
    """The packages as the harness uploads them, imported from a folder of their own."""
    import importlib
    import sys

    from ple import toolbelt

    root = tmp_path / "pkg"
    for rel, data in toolbelt.files(["ple_checks", "ple_solvers"]).items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_bytes(data)
    sys.path.insert(0, str(root))
    try:
        package = importlib.import_module("ple_checks")
        package.checks.LOG = str(tmp_path / "checks.jsonl")
        yield root, package
    finally:
        sys.path.remove(str(root))
        for name in [m for m in sys.modules if m == "ple_checks" or m.startswith("ple_checks.")]:
            del sys.modules[name]


def test_compare(built, tmp_path):
    _, package = built
    result = package.compare("2.8 %", "<= 3 %", rid="R3")
    assert result["passed"] and result["margin"] == pytest.approx(0.2)
    assert result["detail"] == "2.8 % meets <= 3 %"
    assert package.compare("1.1 ft", ">= 12 in")["passed"]
    result = package.compare(3.4, "<= 3 %")
    assert not result["passed"] and result["detail"] == "3.4 % does not meet <= 3 %"
    assert result["margin"] == pytest.approx(-0.4)
    assert package.compare("17 ft", "between 10 ft and 20 ft")["margin"] == pytest.approx(3)
    result = package.compare("12 V", "<= 3 %")
    assert not result["passed"] and result["detail"].startswith("cannot compare: ")
    assert package.compare(["A-1", "A-2", "A-3"], "count = 3")["passed"]
    assert not package.compare(["40 kW", "75 kW"], "sum <= 100 kW")["passed"]
    logged = lines(tmp_path / "checks.jsonl")
    assert logged[0]["check"] == "compare" and logged[0]["rid"] == "R3"
    assert package.selftest() == []


def test_package_runs_on_python_3_9(built):
    import shutil
    import subprocess

    root, _ = built
    found = [p for p in (shutil.which("python3.9"), "/usr/bin/python3") if p]
    script = "import sys; print('%d.%d' % sys.version_info[:2])"
    python = next(
        (
            p
            for p in found
            if subprocess.run([p, "-c", script], capture_output=True, text=True, check=False).stdout.strip() == "3.9"
        ),
        None,
    )
    if python is None:
        pytest.skip("no Python 3.9 here")
    script = (
        f"import sys; sys.path.insert(0, {str(root)!r}); import ple_checks, ple_solvers;"
        " ple_checks.checks._quiet = True; print(ple_checks.selftest(), ple_solvers.selftest());"
        " print(ple_checks.compare('1.1 ft', '>= 12 in')['passed'])"
    )
    run = subprocess.run([python, "-I", "-c", script], capture_output=True, text=True, check=False, timeout=60)
    assert run.returncode == 0, run.stderr
    assert run.stdout.split("\n")[:2] == ["[] []", "True"]


def test_compare_logs_the_value_and_the_limit(built):
    _, package = built
    found = package.compare("2.8 %", "<= 3 %", rid="R3")
    assert (found["value"], found["limit"]) == ("2.8 %", "<= 3 %")


def test_objective_is_logged(log):
    result = checks.objective("duct cost", 1234.5)
    assert result["passed"] is None and (result["objective"], result["value"], result["sense"]) == (
        "duct cost",
        1234.5,
        "min",
    )
    checks.objective("airflow margin", 12, sense="max")
    assert [(x["check"], x["objective"], x["value"], x["sense"]) for x in lines(log)] == [
        ("objective", "duct cost", 1234.5, "min"),
        ("objective", "airflow margin", 12.0, "max"),
    ]
    with pytest.raises(ValueError):
        checks.objective("cost", 1.0, sense="lowest")
    with pytest.raises(ValueError):
        checks.objective("cost", math.nan)
