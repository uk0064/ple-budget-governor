import asyncio
import time

from devtools.fake_eval.sandbox import LocalSandbox
from devtools.fake_eval.session import run_task
from ple import guard
from ple.audit import AuditLine
from ple.guard import compose, desk_for, guarded, pre_finish_check
from tests.helpers import stub_harness


async def run(tmp_path, solve, instruction, agent_timeout_sec=60, **kwargs):
    async with stub_harness(guarded(solve)) as url:
        return await run_task(url, instruction, LocalSandbox(tmp_path), agent_timeout_sec=agent_timeout_sec, **kwargs)


def deliverable(tmp_path, name="output/a.csv"):
    return f"Write your deliverable to `{tmp_path}/{name}`."


async def test_crash_after_work_ends_in_done_with_deliverable_list(tmp_path):
    async def solve(session):
        await session.write_file(f"{tmp_path}/output/a.csv", b"x,y\n1,2\n")
        session.final_message = "wrote a.csv"
        raise RuntimeError("model outage")

    result = await run(tmp_path, solve, deliverable(tmp_path))
    assert result.ended_by == "done"
    assert result.final_message.startswith("wrote a.csv")
    assert f"Deliverables:\n- {tmp_path}/output/a.csv: csv: 2 rows, 2 columns" in result.final_message
    assert result.final_message.endswith("The harness stopped early: RuntimeError: model outage.")


async def test_cancel_while_solving_ends_in_done_within_the_grace(tmp_path):
    async def solve(session):
        desk = desk_for(session)
        await desk.offer(f"{tmp_path}/output/a.csv", b"x\n1\n")
        session.final_message = "partial"
        await asyncio.sleep(3600)

    t0 = time.monotonic()
    result = await run(tmp_path, solve, deliverable(tmp_path), agent_timeout_sec=3, cancel_grace_sec=10.0)
    assert result.ended_by == "done"
    assert result.cancelled
    assert time.monotonic() - t0 < 3 + 3
    assert result.final_message.startswith("partial")
    assert f"- {tmp_path}/output/a.csv: issued" in result.final_message
    assert "stopped early: time is up" in result.final_message


async def test_slow_audit_is_time_boxed(tmp_path, monkeypatch):
    async def never(*args, **kwargs):
        await asyncio.sleep(3600)

    monkeypatch.setattr(guard, "audit", never)

    async def solve(session):
        return "ok"

    result = await run(tmp_path, solve, deliverable(tmp_path), agent_timeout_sec=14)
    assert result.ended_by == "done"
    assert not result.cancelled
    assert result.final_message.startswith("ok")


async def test_intake_sweeps_stale_temp_files(tmp_path):
    out = tmp_path / "output"
    out.mkdir()
    stale = out / ".a.csv.ple-tmp-1234"
    stale.write_text("x")
    seen = []

    async def solve(session):
        seen.append(stale.exists())
        return "ok"

    await run(tmp_path, solve, deliverable(tmp_path))
    assert seen == [False]


async def test_no_deliverables_leaves_final_message_unchanged(tmp_path):
    async def solve(session):
        return "the answer"

    result = await run(tmp_path, solve, "Answer the question in your final message.")
    assert result.final_message == "the answer"


async def test_guard_off_passes_errors_through(tmp_path, monkeypatch):
    monkeypatch.setenv("PLE_OFF", "guard")

    async def solve(session):
        raise RuntimeError("boom")

    result = await run(tmp_path, solve, deliverable(tmp_path))
    assert result.ended_by == "error"


async def test_issue_off_gives_no_desk(tmp_path, monkeypatch):
    monkeypatch.setenv("PLE_OFF", "issue")
    seen = []

    async def solve(session):
        seen.append(desk_for(session))
        return "ok"

    await run(tmp_path, solve, deliverable(tmp_path))
    assert seen == [None]


async def test_pre_finish_check_runs_once_and_names_problems(tmp_path):
    seen = []

    async def solve(session):
        seen.append(await pre_finish_check(session))
        seen.append(await pre_finish_check(session))
        return "ok"

    result = await run(tmp_path, solve, deliverable(tmp_path), agent_timeout_sec=600)
    assert seen[0].startswith("Before you finish, these deliverables need attention:")
    assert f"{tmp_path}/output/a.csv: missing" in seen[0]
    assert seen[1] is None
    assert result.final_message == "ok"


async def test_pre_finish_check_skips_when_little_time_is_left(tmp_path):
    seen = []

    async def solve(session):
        seen.append(await pre_finish_check(session))
        return "ok"

    await run(tmp_path, solve, deliverable(tmp_path), agent_timeout_sec=60)
    assert seen == [None]


def test_compose_shapes():
    assert compose("", None, "TimeoutError: x") == "The harness stopped early: TimeoutError: x."
    assert compose("done", [], None) == "done"


def test_empty_answer_gets_a_fallback_summary():
    lines = [AuditLine("/w/output/a.csv", "ok", "csv: 3 rows, 2 columns")]
    expected = "The model gave no final summary.\nDeliverables:\n- /w/output/a.csv: csv: 3 rows, 2 columns"
    assert compose("", lines, None) == expected


async def test_pre_finish_check_survives_unexpected_errors(tmp_path, monkeypatch):
    from ple.container import ContainerError

    for error in (ContainerError("no answer"), BlockingIOError("no processes")):

        async def failing(*args, error=error, **kwargs):
            raise error

        monkeypatch.setattr(guard, "audit", failing)
        seen = []

        async def solve(session, seen=seen):
            seen.append(await pre_finish_check(session))
            return "ok"

        result = await run(tmp_path, solve, deliverable(tmp_path), agent_timeout_sec=600)
        assert seen == [None]
        assert result.ended_by == "done"
        assert "stopped early" not in result.final_message


async def test_paths_unchanged_since_the_trial_began_are_not_audited_or_listed(tmp_path):
    (tmp_path / "project").mkdir()
    (tmp_path / "project" / "geotech.pdf").write_bytes(b"not really a pdf")
    (tmp_path / "output").mkdir()
    (tmp_path / "output" / "register.csv").write_text("id,status\n1,TBD\n")
    instruction = (
        f"Write a memo reviewing `{tmp_path}/project/geotech.pdf` and save it as `{tmp_path}/output/memo.md`."
        f" Complete the register in `{tmp_path}/output/register.csv`."
    )
    seen = []

    async def solve(session):
        await session.write_file(f"{tmp_path}/output/memo.md", b"# Memo\nok\n")
        seen.append(await pre_finish_check(session))
        return "done"

    result = await run(tmp_path, solve, instruction, agent_timeout_sec=600)
    assert "register.csv" in seen[0]
    assert "geotech.pdf" not in seen[0]
    assert f"- {tmp_path}/output/memo.md: " in result.final_message
    assert f"- {tmp_path}/output/register.csv: " in result.final_message
    assert "geotech.pdf" not in result.final_message


async def test_stamps_follow_a_rewrite(tmp_path):
    path = f"{tmp_path}/output/a.csv"
    seen = []

    async def solve(session):
        seen.append(await guard.stamps(session))
        await session.write_file(path, b"x\n1\n")
        seen.append(await guard.stamps(session))
        await session.write_file(path, b"x\n1\n2\n")
        seen.append(await guard.stamps(session))
        return "ok"

    await run(tmp_path, solve, deliverable(tmp_path))
    assert seen[0] == {}
    assert seen[1][path][:2] == ("file", 4)
    assert seen[2][path][:2] == ("file", 6)


async def test_stamps_of_a_folder_follow_the_files_inside(tmp_path):
    folder = f"{tmp_path}/output/pack"
    seen = []

    async def solve(session):
        await session.write_file(f"{folder}/sheet.csv", b"a\n1\n")
        seen.append(await guard.stamps(session))
        await session.write_file(f"{folder}/sheet.csv", b"a\n1\n2\n")
        seen.append(await guard.stamps(session))
        await session.write_file(f"{folder}/plan.csv", b"b\n")
        seen.append(await guard.stamps(session))
        return "ok"

    await run(tmp_path, solve, f"Write your files to the `{folder}/` folder.")
    assert seen[0][folder][0] == "dir"
    assert len({str(sorted(s[folder][1])) for s in seen}) == 3


async def test_stamps_are_unknown_when_the_container_does_not_answer(tmp_path, monkeypatch):
    from ple.container import ContainerError

    async def failing(*args, **kwargs):
        raise ContainerError("no answer")

    seen = []

    async def solve(session):
        await session.write_file(f"{tmp_path}/output/a.csv", b"x\n1\n")
        monkeypatch.setattr(guard, "probe", failing)
        seen.append(await guard.stamps(session))
        return "ok"

    result = await run(tmp_path, solve, deliverable(tmp_path))
    assert seen == [None]
    assert result.ended_by == "done"


async def test_stamps_are_unknown_without_deliverables(tmp_path):
    seen = []

    async def solve(session):
        seen.append(await guard.stamps(session))
        return "ok"

    await run(tmp_path, solve, "Summarise the project in your answer.")
    assert seen == [None]


async def test_the_project_index_closes_before_the_final_audit(tmp_path, monkeypatch):
    from ple import kb

    (tmp_path / "notes.txt").write_text("Grounding per the general notes.")
    seen = {}
    real = guard._finalize

    async def finalize(session, state):
        seen["index open"] = kb.state_for(session) is not None
        return await real(session, state)

    async def solve(session):
        seen["index during solve"] = kb.state_for(session) is not None
        return "done"

    monkeypatch.setattr(guard, "_finalize", finalize)
    await run(tmp_path, solve, f"Write `{deliverable(tmp_path)}`.")
    assert seen == {"index during solve": True, "index open": False}
