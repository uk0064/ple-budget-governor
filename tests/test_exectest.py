"""Executable deliverables run with the command the instruction states, in a copy of their folder."""

from ple import guard
from tests.test_orchestrator import run

FAILS = "open('ran.txt', 'w').write('x')\nprint('loading QX loads')\nprint(1 / 0)\n"
PASSES = "open('ran.txt', 'w').write('x')\nprint('42')\n"


async def note_for(tmp_path, code, instruction):
    target = tmp_path / "output" / "solve.py"
    seen = {}

    async def solve(session):
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(code)
        seen["note"] = await guard.check_note(session, coverage=False) or ""

    await run(tmp_path, solve, instruction.format(target=target))
    seen["ran_in_place"] = (target.parent / "ran.txt").exists()
    return seen


async def test_a_stated_command_that_fails_is_reported(tmp_path):
    seen = await note_for(tmp_path, FAILS, "Write `{target}`; the grader runs `python3 solve.py` in its folder.")
    assert "`python3 solve.py` exits with 1 in a copy of" in seen["note"] and "ZeroDivisionError" in seen["note"]
    assert not seen["ran_in_place"]


async def test_a_passing_run_says_nothing(tmp_path):
    seen = await note_for(tmp_path, PASSES, "Write `{target}`; the grader runs `python3 solve.py` in its folder.")
    assert "exits with" not in seen["note"] and not seen["ran_in_place"]


async def test_no_stated_command_runs_nothing(tmp_path):
    seen = await note_for(tmp_path, FAILS, "Write `{target}`, a script that sizes the QX feeders.")
    assert "exits with" not in seen["note"]


async def test_exectest_off_runs_nothing(tmp_path, monkeypatch):
    monkeypatch.setenv("PLE_OFF", "exectest")
    seen = await note_for(tmp_path, FAILS, "Write `{target}`; the grader runs `python3 solve.py` in its folder.")
    assert "exits with" not in seen["note"]


def test_a_file_name_is_not_a_command():
    from ple import exectest

    names = ["/w/nodes.csv", "/w/shear_check.md", "/w/output/report.md", "/w/solve.py", "/w/run.sh"]
    text = (
        "Write `nodes.csv`, `shear_check.md` and `./output/report.md`; the grader runs `python3 solve.py`, `./run.sh`."
    )
    assert [c for c, _, _ in exectest.commands(text, names)] == ["python3 solve.py", "./run.sh"]


async def test_a_command_with_a_folder_runs_from_where_that_path_starts(tmp_path):
    seen = await note_for(tmp_path, PASSES, "Write `{target}`; the grader runs `python3 output/solve.py` from the top.")
    assert "exits with" not in seen["note"] and not seen["ran_in_place"]


async def test_a_run_that_rewrites_a_deliverable_is_put_back_and_named(tmp_path):
    target = tmp_path / "output" / "solve.py"
    code = f"open({str(target)!r}, 'w').write('cut short')\n"
    seen = await note_for(tmp_path, code, "Write `{target}`; the grader runs `python3 solve.py` in its folder.")
    assert target.read_text() == code
    assert f"`python3 solve.py` rewrote {target} (the delivered file was put back)" in seen["note"]
