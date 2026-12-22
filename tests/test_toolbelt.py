"""Uploading the check and solver packages to the task container."""

import json
import shlex

from ple import toolbelt
from tests.container import SandboxContainer


def test_packages_follow_switches():
    assert toolbelt.packages({}) == ["ple_checks", "ple_solvers"]
    assert toolbelt.packages({"PLE_OFF": "solvers"}) == ["ple_checks"]
    assert toolbelt.packages({"PLE_OFF": "checks,solvers"}) == []


def test_files_of_the_packages():
    files = toolbelt.files(["ple_checks"])
    assert set(files) == {
        "ple_checks/__init__.py",
        "ple_checks/checks.py",
        "ple_checks/compare.py",
        "ple_checks/limits.py",
        "ple_checks/units.py",
    }
    assert all(isinstance(v, bytes) and v for v in files.values())
    limits = files["ple_checks/limits.py"].decode()
    assert limits.startswith("from __future__ import annotations\n")
    assert "from .units import" in limits and "from ple." not in limits
    assert "strict=" not in files["ple_checks/units.py"].decode()


def test_the_upload_folder_can_be_set(monkeypatch):
    assert toolbelt.dest() == "/tmp/ple-tools"
    monkeypatch.setenv("PLE_TOOLS_DIR", "/scratch/tools")
    assert toolbelt.dest() == "/scratch/tools"


async def test_a_package_whose_selftest_fails_is_left_out(tmp_path):
    class HalfBroken(SandboxContainer):
        async def exec(self, command, timeout_sec=120):
            if command.startswith("python3"):
                return {"exit_code": 0, "output": '{"wrong": ["ple_solvers: route: no path"]}\n'}
            return await super().exec(command, timeout_sec)

    ready = await toolbelt.upload(HalfBroken(tmp_path), ["ple_checks", "ple_solvers"], str(tmp_path / "tools"))
    assert ready.ok and ready.names == ("ple_checks",)
    assert ready.detail == "ple_checks ready; self-test failed: ple_solvers: route: no path"


async def test_upload_writes_and_selftests(tmp_path):
    c = SandboxContainer(tmp_path)
    dest = str(tmp_path / "tools")
    ready = await toolbelt.upload(c, ["ple_checks", "ple_solvers"], dest)
    assert ready.ok and ready.detail == "ple_checks, ple_solvers ready", ready.detail
    assert ready.names == ("ple_checks", "ple_solvers")
    assert (tmp_path / "tools" / "ple_solvers" / "routing.py").exists()

    script = f"import sys; sys.path.insert(0, {dest!r}); import ple_checks; ple_checks.clearance((0,0,0,1,1,1), (3,0,0,4,1,1), 1, rid='R1')"
    await c.exec(f"python3 -c {shlex.quote(script)}", 30)
    line = json.loads((tmp_path / "tools" / "checks.jsonl").read_text())
    assert line["rid"] == "R1" and line["passed"] is True


async def test_upload_reports_a_failure(tmp_path):
    class NoPython(SandboxContainer):
        async def exec(self, command, timeout_sec=120):
            if command.startswith("python3"):
                return {"exit_code": 127, "output": "bash: python3: command not found\n"}
            return await super().exec(command, timeout_sec)

    ready = await toolbelt.upload(NoPython(tmp_path), ["ple_checks"], str(tmp_path / "tools"))
    assert not ready.ok and ready.detail == "upload failed (exit 127): bash: python3: command not found"


async def test_upload_nothing_when_every_package_is_off(tmp_path):
    ready = await toolbelt.upload(SandboxContainer(tmp_path), [], str(tmp_path / "tools"))
    assert not ready.ok and ready.detail == "no packages" and not (tmp_path / "tools").exists()


def test_note_names_the_imports():
    note = toolbelt.note(["ple_checks", "ple_solvers"], "/tmp/ple-tools")
    assert "sys.path.insert(0, '/tmp/ple-tools')" in note
    assert "from ple_checks import compare, clearance" in note and "rid=" in note and "route_many" in note
    assert "ple_solvers" not in toolbelt.note(["ple_checks"], "/tmp/ple-tools")
    assert toolbelt.note([], "/tmp/ple-tools") == ""


def test_note_names_requirement_ids_only_with_the_requirement_records(monkeypatch):
    monkeypatch.setenv("PLE_OFF", "reqs")
    assert "rid=" not in toolbelt.note(["ple_checks"], "/tmp/ple-tools")


async def test_the_upload_is_one_command_per_step(tmp_path):
    class Counting(SandboxContainer):
        def __init__(self, root):
            super().__init__(root)
            self.commands = []

        async def exec(self, command, timeout_sec=120):
            self.commands.append(command)
            return await super().exec(command, timeout_sec)

        async def write_file(self, path, data):
            raise AssertionError("the upload goes through exec")

    c = Counting(tmp_path)
    ready = await toolbelt.upload(c, ["ple_checks", "ple_solvers"], str(tmp_path / "outside"))
    assert ready.ok, ready.detail
    assert len(c.commands) == 2
    assert (tmp_path / "outside" / "ple_checks" / "limits.py").read_bytes() == toolbelt.files(["ple_checks"])[
        "ple_checks/limits.py"
    ]
