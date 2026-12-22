import os
import time
from pathlib import Path

from ple.audit import AuditLine, audit, for_final_message, for_model, problems
from ple.manifest import Deliverable, Manifest, extract
from ple.workers import Workers
from tests.container import SandboxContainer
from tests.files import make_zip


def manifest(tmp_path, *deliverables):
    return Manifest(str(tmp_path), list(deliverables))


async def test_audit_states(tmp_path):
    (tmp_path / "a.csv").write_text("x\n1\n")
    (tmp_path / "basis.md").write_text("")
    (tmp_path / "r.json").write_text("{")
    (tmp_path / "x.md").mkdir()
    m = manifest(
        tmp_path,
        Deliverable(str(tmp_path / "a.csv"), "csv", "file"),
        Deliverable(str(tmp_path / "memo.docx"), "docx", "file"),
        Deliverable(str(tmp_path / "basis.md"), "text", "file"),
        Deliverable(str(tmp_path / "r.json"), "json", "file"),
        Deliverable(str(tmp_path / "x.md"), "text", "file"),
    )
    lines = await audit(SandboxContainer(tmp_path), m, Workers(), timeout_sec=60)
    assert {Path(line.path).name: line.state for line in lines} == {
        "a.csv": "ok",
        "memo.docx": "missing",
        "basis.md": "empty",
        "r.json": "invalid",
        "x.md": "not a regular file",
    }


async def test_zip_missing_members_are_warned(tmp_path):
    z = tmp_path / "output" / "submission.zip"
    z.parent.mkdir()
    z.write_bytes(make_zip({"calc.csv": b"a\n1\n"}))
    m = manifest(tmp_path, Deliverable(str(z), "zip", "file", ("calc.csv", "basis.md")))
    (line,) = await audit(SandboxContainer(tmp_path), m, Workers(), timeout_sec=60)
    assert line.state == "ok"
    assert "missing from the zip: basis.md" in line.warnings


async def test_files_newer_than_the_zip_are_warned(tmp_path):
    z = tmp_path / "output" / "submission.zip"
    z.parent.mkdir()
    z.write_bytes(make_zip({"register.csv": b"a\n1\n"}))
    old = time.time() - 600
    os.utime(z, (old, old))
    (z.parent / "register.csv").write_text("a\n2\n")
    (z.parent / f".x{'.ple-tmp-'}1").write_text("temp")
    m = manifest(tmp_path, Deliverable(str(z), "zip", "file"))
    (line,) = await audit(SandboxContainer(tmp_path), m, Workers(), timeout_sec=60)
    assert any("changed after the zip was written: register.csv" == w for w in line.warnings)


async def test_directory_deliverable_lists_and_checks_its_files(tmp_path):
    out = tmp_path / "output"
    out.mkdir()
    (out / "note.md").write_text("# Note")
    (out / "bad.json").write_text("{")
    m = manifest(tmp_path, Deliverable(str(out), None, "dir"))
    (line,) = await audit(SandboxContainer(tmp_path), m, Workers(), timeout_sec=60)
    assert line.state == "invalid"
    assert "bad.json" in line.detail


async def test_empty_and_missing_directory_deliverables(tmp_path):
    (tmp_path / "output").mkdir()
    m = manifest(
        tmp_path,
        Deliverable(str(tmp_path / "output"), None, "dir"),
        Deliverable(str(tmp_path / "figures"), None, "dir"),
    )
    states = [line.state for line in await audit(SandboxContainer(tmp_path), m, Workers(), timeout_sec=60)]
    assert states == ["empty", "missing"]


async def test_audit_out_of_time_reports_unchecked(tmp_path):
    (tmp_path / "a.csv").write_text("x\n1\n")
    m = manifest(tmp_path, Deliverable(str(tmp_path / "a.csv"), "csv", "file"))
    (line,) = await audit(SandboxContainer(tmp_path), m, Workers(), timeout_sec=0)
    assert line.state == "unchecked"


def test_problems_include_warnings_of_ok_lines():
    lines = [AuditLine("/w/a.csv", "ok", "csv: 2 rows", ("placeholder values: TBD (1)",))]
    assert problems(lines) == ["/w/a.csv: placeholder values: TBD (1)"]


def test_for_model_is_none_when_all_ok_and_lists_problems_otherwise():
    assert for_model([AuditLine("/w/a.csv", "ok", "csv: 2 rows, 1 columns")]) is None
    msg = for_model([AuditLine("/w/m.docx", "missing", "missing")])
    assert msg.startswith("Before you finish, these deliverables need attention:\n- /w/m.docx: missing")
    assert msg.endswith("Fix them if you can, then give your final summary.")


def test_final_message_lists_present_files_without_verdicts():
    lines = [
        AuditLine("/w/a.csv", "ok", "csv: 2 rows, 1 columns"),
        AuditLine("/w/b.xlsx", "invalid", "could not be parsed: memory", size=4096),
        AuditLine("/w/c.json", "empty", "empty file", size=0),
        AuditLine("/w/d", "not a regular file", "a symlink"),
        AuditLine("/w/m.docx", "missing", "missing"),
        AuditLine("/w/u.md", "unchecked", "not checked: time ran out"),
    ]
    assert for_final_message(lines) == (
        "Deliverables:\n- /w/a.csv: csv: 2 rows, 1 columns\n- /w/b.xlsx: present, 4096 bytes"
        "\n- /w/c.json: present, 0 bytes\n- /w/d: present"
    )
    assert for_final_message([AuditLine("/w/m.docx", "missing", "missing")]) == ""
    assert for_final_message([AuditLine("/w/output", "empty", "no files")]) == ""


async def test_an_unreadable_file_carries_its_size(tmp_path):
    (tmp_path / "out").mkdir()
    (tmp_path / "out" / "a.json").write_bytes(b"{broken")
    manifest = extract("Write `out/a.json`.", str(tmp_path))
    [line] = await audit(SandboxContainer(tmp_path), manifest, Workers(), timeout_sec=30)
    assert (line.state, line.size) == ("invalid", 7)


async def test_a_file_at_a_path_with_no_extension_is_checked_as_a_file(tmp_path):
    (tmp_path / "output").mkdir()
    (tmp_path / "output" / "answer").write_text("42\n")
    manifest = extract("Write your answer to `output/answer`.", str(tmp_path))
    [line] = await audit(SandboxContainer(tmp_path), manifest, Workers(), timeout_sec=30)
    assert line.state == "ok"


def test_the_nudge_says_to_leave_paths_the_task_does_not_ask_for():
    note = for_model([AuditLine("/w/a.csv", "missing", "missing")])
    assert "If a path here is not one the task asks you to produce, leave it alone." in note


async def test_audit_lines_carry_content_when_asked(tmp_path):
    z = tmp_path / "output" / "submission.zip"
    z.parent.mkdir()
    z.write_bytes(make_zip({"calc.csv": b"a\n1\n"}))
    m = manifest(tmp_path, Deliverable(str(z), "zip", "file", ("calc.csv",)))
    (plain,) = await audit(SandboxContainer(tmp_path), m, Workers(), timeout_sec=60)
    (line,) = await audit(SandboxContainer(tmp_path), m, Workers(), timeout_sec=60, content=True)
    assert plain.content is None
    assert line.content[str(z)].tables[0].name == "calc.csv"


def test_scratch_files_are_listed():
    from ple.audit import scratch

    files = [
        "calc.py",
        "__pycache__/calc.cpython-312.pyc",
        "notes.tmp",
        "~$report.docx",
        ".DS_Store",
        "figs/plan.png",
        ".ipynb_checkpoints/loads-checkpoint.ipynb",
        "ple-outputs/bash-3.txt",
        "report.docx",
        "old/report.docx.bak",
    ]
    assert scratch(files) == [
        "__pycache__/calc.cpython-312.pyc",
        "notes.tmp",
        "~$report.docx",
        ".DS_Store",
        ".ipynb_checkpoints/loads-checkpoint.ipynb",
        "ple-outputs/bash-3.txt",
        "old/report.docx.bak",
    ]


def scratchy(tmp_path):
    out = tmp_path / "output"
    (out / "__pycache__").mkdir(parents=True)
    (out / "note.md").write_text("# Note")
    (out / "__pycache__" / "calc.cpython-312.pyc").write_bytes(b"\0")
    (tmp_path / "solve.py").write_text("print(1)\n")
    (tmp_path / "__pycache__").mkdir()
    (tmp_path / "__pycache__" / "solve.cpython-312.pyc").write_bytes(b"\0")
    (tmp_path / "memo.md").write_text("# Memo")
    return manifest(
        tmp_path, Deliverable(str(out), None, "dir"), Deliverable(str(tmp_path / "memo.md"), "text", "file")
    )


async def test_only_directory_deliverables_are_scanned(tmp_path):
    folder, memo = await audit(SandboxContainer(tmp_path), scratchy(tmp_path), Workers(), timeout_sec=60)
    assert folder.warnings == (
        "scratch files a grader would also receive: __pycache__/calc.cpython-312.pyc; delete them",
    )
    assert memo.warnings == ()  # the script and its cache beside a single file are not scanned


async def test_lean_follows_its_switch(tmp_path, monkeypatch):
    m = scratchy(tmp_path)
    folder, _ = await audit(SandboxContainer(tmp_path), m, Workers(), timeout_sec=60)
    assert [w for w in folder.warnings if "scratch" in w]
    monkeypatch.setenv("PLE_OFF", "lean")
    folder, _ = await audit(SandboxContainer(tmp_path), m, Workers(), timeout_sec=60)
    assert not [w for w in folder.warnings if "scratch" in w]
