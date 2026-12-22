"""Moving a task through its states by budget share: the schedule, the briefs and the first-version rule."""

import json
from dataclasses import dataclass

from devtools.fake_eval.sandbox import LocalSandbox
from devtools.fake_eval.session import run_task
from ple import guard, orchestrator, trace
from ple.guard import guarded
from ple.playbooks import LINES
from tests.helpers import stub_harness


@dataclass
class Spend:
    spent_usd: float = 0.0
    limit_usd: float | None = 1.0
    priced: bool = True


def events(session) -> dict[str, int]:
    """The trial's events so far, less the intake's probe, helpers' upload and placeholders, which every trial has."""
    intake = ("probe", "toolbelt", "playbook", "stubs", "stub")
    return {kind: count for kind, count in trace.counts(session).items() if kind not in intake}


async def run(tmp_path, solve, instruction, agent_timeout_sec=6000):
    async def answer(session):
        await solve(session)
        return "ok"

    async with stub_harness(guarded(answer)) as url:
        return await run_task(url, instruction, LocalSandbox(tmp_path), agent_timeout_sec=agent_timeout_sec)


async def test_missing_deliverables_names_what_is_not_there(tmp_path):
    a, b = tmp_path / "output" / "a.csv", tmp_path / "output" / "b.json"
    seen = {}

    async def solve(session):
        await session.write_file(str(a), b"x\n1\n")
        seen["missing"] = await guard.missing_deliverables(session)

    await run(tmp_path, solve, f"Write `{a}` and `{b}`.")
    assert seen["missing"] == [str(b)]


async def test_an_empty_file_is_still_missing(tmp_path):
    a = tmp_path / "output" / "a.csv"
    seen = {}

    async def solve(session):
        await session.write_file(str(a), b"")
        seen["missing"] = await guard.missing_deliverables(session)

    await run(tmp_path, solve, f"Write `{a}`.")
    assert seen["missing"] == [str(a)]


async def test_a_folder_deliverable_needs_a_file_inside(tmp_path):
    folder = tmp_path / "output" / "pack"
    seen = {}

    async def solve(session):
        seen["absent"] = await guard.missing_deliverables(session)
        await session.write_file(f"{folder}/empty.txt", b"")
        seen["empty"] = await guard.missing_deliverables(session)
        await session.write_file(f"{folder}/sheet.csv", b"a\n1\n")
        seen["filled"] = await guard.missing_deliverables(session)

    await run(tmp_path, solve, f"Write your files to the `{folder}/` folder.")
    assert seen == {"absent": [str(folder)], "empty": [str(folder)], "filled": []}


async def test_a_folder_holding_only_what_it_came_with_is_missing(tmp_path):
    folder = tmp_path / "output" / "pack"
    folder.mkdir(parents=True)
    (folder / "old.csv").write_text("a\n1\n")
    seen = {}

    async def solve(session):
        seen["before"] = await guard.missing_deliverables(session)
        await session.write_file(f"{folder}/new.csv", b"a\n2\n")
        seen["after"] = await guard.missing_deliverables(session)

    await run(tmp_path, solve, f"Write your files to the `{folder}/` folder.")
    assert seen == {"before": [str(folder)], "after": []}


async def test_a_shipped_input_is_not_a_first_version(tmp_path):
    form = tmp_path / "forms" / "sheet.csv"
    form.parent.mkdir()
    form.write_text("a,b\n")
    seen = {}

    async def solve(session):
        seen["versions"] = await guard.first_versions(session)
        await orchestrator.before_call(session, Spend(spent_usd=0.05))
        seen["counts"] = events(session)

    await run(tmp_path, solve, f"Write the values into `{form}`.")
    assert seen["versions"] == ([], [])
    assert "first-version" not in seen["counts"]


async def test_a_shipped_input_counts_once_it_changes(tmp_path):
    form = tmp_path / "forms" / "sheet.csv"
    form.parent.mkdir()
    form.write_text("a,b\n")
    seen = {}

    async def solve(session):
        await session.write_file(str(form), b"a,b\n1,2\n")
        seen["versions"] = await guard.first_versions(session)
        await orchestrator.before_call(session, Spend(spent_usd=0.05))
        seen["counts"] = events(session)

    await run(tmp_path, solve, f"Write the values into `{form}`.")
    assert seen["versions"] == ([str(form)], [])
    assert seen["counts"].get("first-version") == 1


async def test_a_failed_probe_reports_nothing_missing(tmp_path, monkeypatch):
    a = tmp_path / "output" / "a.csv"
    seen = {}

    async def failing(*args, **kwargs):
        raise RuntimeError("container went away")

    async def solve(session):
        monkeypatch.setattr(guard, "probe", failing)
        seen["missing"] = await guard.missing_deliverables(session)
        seen["brief"] = await orchestrator.before_call(session, Spend(spent_usd=0.30))
        seen["counts"] = events(session)

    await run(tmp_path, solve, f"Write `{a}`.")
    assert seen["missing"] == []
    assert "first-version" not in seen["counts"]
    assert seen["brief"].startswith("Stage 3, first version (30% of the budget used).")


def test_deliver_rides_on_a_tool_result():
    messages = [{"role": "assistant", "content": None}, {"role": "tool", "tool_call_id": "c", "content": "ok"}]
    orchestrator.deliver(messages, "Stage 2.")
    assert messages[-1] == {"role": "tool", "tool_call_id": "c", "content": "ok\n\nStage 2."}
    assert len(messages) == 2


def test_deliver_follows_a_text_answer_as_a_user_message():
    messages = [{"role": "assistant", "content": "done"}]
    orchestrator.deliver(messages, "Stage 2.")
    assert messages[-1] == {"role": "user", "content": "Stage 2."}


def test_deliver_joins_a_user_message_the_loop_just_added():
    messages = [
        {"role": "system", "content": "s"},
        {"role": "user", "content": "task"},
        {"role": "assistant", "content": "done"},
        {"role": "user", "content": "Fix the file."},
    ]
    orchestrator.deliver(messages, "Stage 5.")
    assert len(messages) == 4
    assert messages[-1] == {"role": "user", "content": "Fix the file.\n\nStage 5."}


def test_deliver_never_rewrites_the_instruction():
    messages = [{"role": "system", "content": "s"}, {"role": "user", "content": "task"}]
    orchestrator.deliver(messages, "Stage 2.")
    assert [m["content"] for m in messages] == ["s", "task", "Stage 2."]


async def test_schedule_note_names_the_budget_and_the_paths(tmp_path):
    a = tmp_path / "output" / "a.csv"
    seen = {}

    async def solve(session):
        seen["note"] = orchestrator.schedule_note(session, Spend(limit_usd=2.75))
        seen["money"] = orchestrator.schedule_note(session, Spend(limit_usd=None))

    await run(tmp_path, solve, f"Write `{a}`.", agent_timeout_sec=1800)
    assert seen["note"].startswith(
        "\n\nHow this task is run\nYou have US$2.75 of model spend and about 30 minutes. The work moves through stages"
    )
    assert seen["note"].endswith(f"\nDeliverables: {a}")
    assert "\nYou have about 30 minutes. " in seen["money"]


async def test_a_schedule_without_named_deliverables_has_no_deliverables_line(tmp_path):
    seen = {}

    async def solve(session):
        seen["note"] = orchestrator.schedule_note(session, Spend())

    await run(tmp_path, solve, "Answer the question in your final message.")
    assert "How this task is run" in seen["note"]
    assert "Deliverables:" not in seen["note"]


async def test_no_cap_and_no_deadline_means_no_budget_moves(tmp_path):
    a = tmp_path / "output" / "a.csv"
    seen = {}

    async def solve(session):
        for name, spend in (("no cap", Spend(spent_usd=5.0, limit_usd=None)), ("no price", Spend(5.0, 1.0, False))):
            seen[name] = (
                orchestrator.schedule_note(session, spend),
                orchestrator.budget_tag(session, spend),
                await orchestrator.before_call(session, spend),
                orchestrator.share_used(session, spend),
            )

    await run(tmp_path, solve, f"Write `{a}`.", agent_timeout_sec=None)
    assert seen == {"no cap": ("", "", None, None), "no price": ("", "", None, None)}


async def test_briefs_follow_the_share_used(tmp_path):
    a = tmp_path / "output" / "a.csv"
    seen = {}

    async def solve(session):
        seen["early"] = await orchestrator.before_call(session, Spend(spent_usd=0.05))
        seen["basis"] = await orchestrator.before_call(session, Spend(spent_usd=0.12))
        seen["same"] = await orchestrator.before_call(session, Spend(spent_usd=0.15))
        seen["compute"] = await orchestrator.before_call(session, Spend(spent_usd=0.21))
        seen["quiet"] = await orchestrator.before_call(session, Spend(spent_usd=0.24))
        seen["late"] = await orchestrator.before_call(session, Spend(spent_usd=0.26))
        seen["tag"] = orchestrator.budget_tag(session, Spend(spent_usd=0.41))
        seen["counts"] = events(session)

    await run(tmp_path, solve, f"Write `{a}`.")
    assert seen["early"] is None
    assert seen["basis"] == (
        "Stage 2, basis (12% of the budget used). Stop reading for now. Settle the requirements each deliverable"
        " must meet, the inputs you will use and where each comes from, and the method."
        " Record each hard requirement with the requirement tool."
    )
    assert seen["same"] is None
    assert seen["compute"] == (
        f"Stage 3, first version (21% of the budget used). Write a complete first version of every deliverable now: {a}."
        " Every required file, sheet, table and section must exist, with provisional values where you are not sure."
        " Then improve it in place; do not start over."
        " If you produce them with a script, keep it re-runnable and outside the deliverable folders."
        f" {LINES['calc']['compute']}"
    )
    assert seen["quiet"] is None
    assert seen["late"] == (
        f"26% of the budget is used and these deliverables do not exist yet: {a}."
        " Write them now, complete, with what you have. Nothing else matters until they exist."
    )
    assert seen["tag"] == "[41% of the budget used]"
    assert seen["counts"] == {"state": 2, "first-version-late": 1}


async def test_the_basis_brief_names_the_requirement_tool_only_when_it_exists(tmp_path, monkeypatch):
    monkeypatch.setenv("PLE_OFF", "reqs")
    seen = {}

    async def solve(session):
        seen["basis"] = await orchestrator.before_call(session, Spend(spent_usd=0.12))

    await run(tmp_path, solve, f"Write `{tmp_path}/output/a.csv`.")
    assert seen["basis"].endswith("and the method.")


async def test_entering_compute_with_every_deliverable_written_asks_for_improvement(tmp_path):
    a = tmp_path / "output" / "a.csv"
    seen = {}

    async def solve(session):
        await session.write_file(str(a), b"x\n1\n")
        seen["compute"] = await orchestrator.before_call(session, Spend(spent_usd=0.22))
        seen["later"] = await orchestrator.before_call(session, Spend(spent_usd=0.30))
        seen["counts"] = events(session)

    await run(tmp_path, solve, f"Write `{a}`.")
    assert seen["compute"] == (
        "Stage 4, improve (22% of the budget used). A first version of every deliverable exists."
        " Improve the deliverables in place; do not start over."
        " Finish one part, put it into the files, then take the next."
        f" {LINES['calc']['compute']}"
    )
    assert seen["later"] is None
    assert seen["counts"] == {"first-version": 1, "version": 1, "state": 1}


async def test_time_alone_moves_the_states(tmp_path):
    seen = {}

    async def solve(session):
        session.deadline -= 300  # 30% of the time gone
        seen["brief"] = await orchestrator.before_call(session, Spend(limit_usd=None))
        seen["tag"] = orchestrator.budget_tag(session, Spend(limit_usd=None))

    await run(tmp_path, solve, f"Write `{tmp_path}/output/a.csv`.", agent_timeout_sec=1000)
    assert seen["brief"].startswith("Stage 3, first version (30% of the budget used).")
    assert seen["tag"] == "[30% of the budget used]"


async def test_states_off_sends_nothing(tmp_path, monkeypatch):
    monkeypatch.setenv("PLE_OFF", "states")
    seen = {}

    async def solve(session):
        spend = Spend(spent_usd=0.30)
        seen["all"] = (
            orchestrator.schedule_note(session, spend),
            orchestrator.budget_tag(session, spend),
            await orchestrator.before_call(session, spend),
        )

    await run(tmp_path, solve, f"Write `{tmp_path}/output/a.csv`.")
    assert seen["all"] == ("", "", None)


async def test_a_failure_inside_a_brief_never_reaches_the_loop(tmp_path, monkeypatch):
    seen = {}

    async def failing(session):
        raise RuntimeError("bug")

    async def solve(session):
        monkeypatch.setattr(guard, "first_versions", failing)
        seen["brief"] = await orchestrator.before_call(session, Spend(spent_usd=0.30))

    await run(tmp_path, solve, f"Write `{tmp_path}/output/a.csv`.")
    assert seen == {"brief": None}


# --- check, QA, issue and the stop ---


def real_spend(spent, limit=1.0):
    from ple.budget import Spend as RealSpend

    spend = RealSpend("gemini-4-neon", limit)
    spend.spent_usd = spent
    return spend


NOTHING = "You answered without calling a tool, but these deliverables do not exist yet: {}. Write them now, then answer again."
QA = "These problems remain in the issued files. Fix only these, then answer again.\n\n"


async def test_on_text_with_states_off_is_the_one_pre_finish_check(tmp_path, monkeypatch):
    monkeypatch.setenv("PLE_OFF", "states")
    a = tmp_path / "output" / "a.csv"
    seen = {}

    async def solve(session):
        seen["first"] = await orchestrator.on_text(session, Spend())
        seen["second"] = await orchestrator.on_text(session, Spend())

    await run(tmp_path, solve, f"Write `{a}`.")
    assert seen["first"].startswith("Before you finish, these deliverables need attention:")
    assert seen["second"] is None


async def test_out_of_budget_is_95_percent_with_states_on_and_90_without(tmp_path, monkeypatch):
    seen = {}

    async def solve(session):
        seen["on"] = [orchestrator.out_of_budget(session, real_spend(s)) for s in (0.92, 0.95, 0.99)]
        seen["counts"] = events(session)
        seen["no cap"] = orchestrator.out_of_budget(session, real_spend(50.0, None))
        monkeypatch.setenv("PLE_OFF", "states")
        seen["off"] = [orchestrator.out_of_budget(session, real_spend(s)) for s in (0.89, 0.92)]

    await run(tmp_path, solve, f"Write `{tmp_path}/output/a.csv`.")
    assert seen["on"] == [False, True, True]
    assert seen["counts"] == {"stop": 1}
    assert seen["no cap"] is False
    assert seen["off"] == [False, True]


async def test_no_return_when_the_caps_are_spent(tmp_path):
    a = tmp_path / "output" / "a.csv"
    seen = {}

    async def solve(session):
        seen["answers"] = [await orchestrator.on_text(session, Spend(spent_usd=0.30)) for _ in range(5)]
        seen["counts"] = events(session)

    await run(tmp_path, solve, f"Write `{a}`.")
    assert seen["answers"][:3] == [NOTHING.format(a)] * 3
    assert seen["answers"][3].startswith("Before you finish, these deliverables need attention:")
    assert f"{a}: missing" in seen["answers"][3]
    assert seen["answers"][4] is None
    assert seen["counts"]["return"] == 3
    assert seen["counts"]["check-note"] == 1


async def test_answers_before_a_first_version_is_due_are_sent_back_past_the_caps(tmp_path):
    a = tmp_path / "output" / "a.csv"
    seen = {}

    async def solve(session):
        seen["answers"] = [await orchestrator.on_text(session, Spend(spent_usd=0.10)) for _ in range(17)]
        seen["counts"] = events(session)

    await run(tmp_path, solve, f"Write `{a}`.")
    assert seen["answers"][:15] == [NOTHING.format(a)] * 15
    assert seen["answers"][15].startswith("Before you finish, these deliverables need attention:")
    assert seen["answers"][16] is None
    assert seen["counts"]["return"] == 15


async def test_with_sendback_off_the_caps_count_from_the_first_answer(tmp_path, monkeypatch):
    monkeypatch.setenv("PLE_OFF", "sendback")
    a = tmp_path / "output" / "a.csv"
    seen = {}

    async def solve(session):
        seen["answers"] = [await orchestrator.on_text(session, Spend(spent_usd=0.10)) for _ in range(5)]
        seen["counts"] = events(session)

    await run(tmp_path, solve, f"Write `{a}`.")
    assert seen["answers"][:3] == [NOTHING.format(a)] * 3
    assert seen["answers"][3].startswith("Before you finish, these deliverables need attention:")
    assert seen["counts"]["return"] == 3


async def test_with_no_budget_to_measure_early_answers_are_still_limited(tmp_path):
    a = tmp_path / "output" / "a.csv"
    seen = {}

    async def solve(session):
        unmeasured = Spend(spent_usd=5.0, limit_usd=None)
        seen["answers"] = [await orchestrator.on_text(session, unmeasured) for _ in range(16)]

    await run(tmp_path, solve, f"Write `{a}`.")
    assert seen["answers"][:15] == [NOTHING.format(a)] * 15
    assert seen["answers"][15].startswith("Before you finish, these deliverables need attention:")


async def test_an_early_answer_with_sound_files_is_not_sent_back(tmp_path):
    a = tmp_path / "output" / "a.json"
    seen = {}

    async def solve(session):
        await session.write_file(str(a), b'{"a": 1}')
        seen["answers"] = [await orchestrator.on_text(session, Spend(spent_usd=0.10)) for _ in range(2)]
        seen["counts"] = events(session)
        seen["early"] = orchestrator.start(session).governor.early

    await run(tmp_path, solve, f"Write `{a}`.")
    assert seen["answers"] == [None, None]
    assert "return" not in seen["counts"]
    assert seen["counts"]["state"] == 2
    assert seen["early"] == 0


async def test_an_answer_with_sound_files_finishes(tmp_path):
    a = tmp_path / "output" / "a.json"
    seen = {}

    async def solve(session):
        await session.write_file(str(a), b'{"a": 1}')
        seen["answers"] = [await orchestrator.on_text(session, Spend(spent_usd=0.30)) for _ in range(2)]
        seen["counts"] = events(session)

    await run(tmp_path, solve, f"Write `{a}`.")
    assert seen["answers"] == [None, None]
    assert "return" not in seen["counts"]


async def test_the_same_problems_are_sent_twice_at_most(tmp_path):
    a = tmp_path / "output" / "a.json"
    seen = {}

    async def solve(session):
        await session.write_file(str(a), b"{broken")
        seen["answers"] = [await orchestrator.on_text(session, Spend(spent_usd=0.30)) for _ in range(3)]
        seen["counts"] = events(session)

    await run(tmp_path, solve, f"Write `{a}`.")
    check, qa, last = seen["answers"]
    assert check.startswith("Before you finish, these deliverables need attention:")
    assert qa == QA + check
    assert last is None
    assert seen["counts"]["return"] == 1


async def test_new_problems_after_a_fix_are_sent_back_again(tmp_path):
    a = tmp_path / "output" / "a.json"
    seen = {}

    async def solve(session):
        await session.write_file(str(a), b"{broken")
        seen["check"] = await orchestrator.on_text(session, Spend(spent_usd=0.30))
        await session.write_file(str(a), b"")
        seen["qa"] = await orchestrator.on_text(session, Spend(spent_usd=0.30))
        await session.write_file(str(a), b"[1, 2")
        seen["again"] = await orchestrator.on_text(session, Spend(spent_usd=0.30))

    await run(tmp_path, solve, f"Write `{a}`.")
    assert seen["qa"].startswith(QA)
    assert seen["again"].startswith("Before you finish, these deliverables need attention:")
    assert seen["again"] != seen["check"]


async def test_an_answer_is_not_sent_back_when_time_is_short_or_the_nudge_is_off(tmp_path, monkeypatch):
    seen = {}

    async def solve(session):
        seen["short"] = await orchestrator.on_text(session, Spend())

    await run(tmp_path, solve, f"Write `{tmp_path}/output/a.csv`.", agent_timeout_sec=120)

    async def solve_off(session):
        seen["off"] = await orchestrator.on_text(session, Spend())

    monkeypatch.setenv("PLE_OFF", "nudge")
    await run(tmp_path, solve_off, f"Write `{tmp_path}/output/a.csv`.")
    assert seen == {"short": None, "off": None}


async def test_returns_are_capped_without_a_cap_or_a_deadline(tmp_path):
    a = tmp_path / "output" / "a.csv"
    seen = {}

    async def solve(session):
        seen["answers"] = [await orchestrator.on_text(session, Spend(limit_usd=None)) for _ in range(16)]

    await run(tmp_path, solve, f"Write `{a}`.", agent_timeout_sec=None)
    assert seen["answers"][:15] == [NOTHING.format(a)] * 15
    assert seen["answers"][15].startswith("Before you finish, these deliverables need attention:")


async def test_no_return_when_the_budget_is_nearly_spent(tmp_path):
    a = tmp_path / "output" / "a.csv"
    seen = {}

    async def solve(session):
        seen["answer"] = await orchestrator.on_text(session, Spend(spent_usd=0.83))
        seen["counts"] = events(session)

    await run(tmp_path, solve, f"Write `{a}`.")
    assert seen["answer"].startswith("Before you finish, these deliverables need attention:")
    assert "return" not in seen["counts"]


async def test_a_failure_in_on_text_falls_back_to_the_pre_finish_check(tmp_path, monkeypatch):
    seen = {}

    async def failing(session):
        raise RuntimeError("bug")

    async def solve(session):
        monkeypatch.setattr(guard, "first_versions", failing)
        seen["answer"] = await orchestrator.on_text(session, Spend(spent_usd=0.30))

    await run(tmp_path, solve, f"Write `{tmp_path}/output/a.csv`.")
    assert seen["answer"].startswith("Before you finish, these deliverables need attention:")


async def test_the_check_brief_carries_what_the_checks_found(tmp_path):
    a = tmp_path / "output" / "a.json"
    seen = {}

    async def solve(session):
        await session.write_file(str(a), b"{broken")
        seen["check"] = await orchestrator.before_call(session, Spend(spent_usd=0.72))
        seen["counts"] = events(session)

    await run(tmp_path, solve, f"Write `{a}`.")
    head = (
        "Stage 5, check (72% of the budget used). Stop adding scope. Open each deliverable and check it against"
        " the task's requirements; fix only what is wrong."
        f" {LINES['calc']['check']}"
    )
    assert seen["check"].startswith(head + "\n\nBefore you finish, these deliverables need attention:")
    assert seen["counts"] == {"first-version": 1, "version": 1, "state": 1, "check-note": 1, "audit": 1, "problem": 1}


async def test_the_check_brief_stands_alone_when_nothing_is_wrong(tmp_path):
    a = tmp_path / "output" / "a.json"
    seen = {}

    async def solve(session):
        await session.write_file(str(a), b'{"a": 1}')
        seen["check"] = await orchestrator.before_call(session, Spend(spent_usd=0.72))
        seen["qa"] = await orchestrator.before_call(session, Spend(spent_usd=0.81))

    await run(tmp_path, solve, f"Write `{a}`.")
    assert seen["check"].endswith(f"fix only what is wrong. {LINES['calc']['check']}")
    assert seen["qa"] is None


async def test_qa_by_budget_sends_what_still_remains(tmp_path):
    a = tmp_path / "output" / "a.json"
    seen = {}

    async def solve(session):
        await session.write_file(str(a), b"{broken")
        seen["qa"] = await orchestrator.before_call(session, Spend(spent_usd=0.81))

    await run(tmp_path, solve, f"Write `{a}`.")
    assert seen["qa"].startswith(QA + "Before you finish, these deliverables need attention:")


async def test_the_issue_brief_names_the_paths_and_what_is_missing(tmp_path):
    a, b = tmp_path / "output" / "a.csv", tmp_path / "output" / "b.json"
    seen = {}

    async def solve(session):
        await session.write_file(str(a), b"x\n1\n")
        seen["issue"] = await orchestrator.before_call(session, Spend(spent_usd=0.87))
        seen["counts"] = events(session)

    await run(tmp_path, solve, f"Write `{a}` and `{b}`.")
    assert seen["issue"] == (
        "Stage 6, issue (87% of the budget used). The budget is almost spent, so start nothing new."
        f" Make sure every deliverable is at its path: {a}, {b}."
        f" Still missing: {b}. Write the best version you have now."
        " Then answer without calling a tool: your final summary."
    )
    assert seen["counts"] == {"state": 1, "issue": 1}


async def test_the_issue_brief_with_everything_delivered(tmp_path):
    a = tmp_path / "output" / "a.csv"
    seen = {}

    async def solve(session):
        await session.write_file(str(a), b"x\n1\n")
        seen["issue"] = await orchestrator.before_call(session, Spend(spent_usd=0.87))

    await run(tmp_path, solve, f"Write `{a}`.")
    assert seen["issue"] == (
        "Stage 6, issue (87% of the budget used). The budget is almost spent, so start nothing new."
        f" Make sure every deliverable is at its path: {a}."
        " Then answer without calling a tool: your final summary."
    )


async def test_an_answer_in_the_issue_state_finishes(tmp_path):
    a = tmp_path / "output" / "a.csv"
    seen = {}

    async def solve(session):
        await orchestrator.before_call(session, Spend(spent_usd=0.87))
        seen["answer"] = await orchestrator.on_text(session, Spend(spent_usd=0.88))

    await run(tmp_path, solve, f"Write `{a}`.")
    assert seen == {"answer": None}


async def test_a_brief_that_fails_is_noted_in_the_trial_log(tmp_path, monkeypatch):
    target = tmp_path / "output" / "a.csv"
    seen = {}

    async def broken(session):
        raise RuntimeError("container went away")

    monkeypatch.setattr(guard, "first_versions", broken)

    async def solve(session):
        seen["brief"] = await orchestrator.before_call(session, Spend(spent_usd=0.30))
        seen["skipped"] = trace.counts(session).get("skipped")
        await trace.flush(session)

    result = await run(tmp_path, solve, f"Write `{target}`.")
    assert seen == {"brief": None, "skipped": 1}
    assert "ple: skipped: brief: RuntimeError: container went away" in result.logs


async def test_a_first_version_probe_that_fails_is_noted_in_the_trial_log(tmp_path, monkeypatch):
    target = tmp_path / "output" / "a.csv"
    seen = {}

    async def broken(session, state):
        raise RuntimeError("container went away")

    monkeypatch.setattr(guard, "_first_versions", broken)

    async def solve(session):
        seen["versions"] = await guard.first_versions(session)
        await trace.flush(session)

    result = await run(tmp_path, solve, f"Write `{target}`.")
    assert seen["versions"] == ([], [])
    assert "ple: skipped: first-version probe: RuntimeError: container went away" in result.logs


STANDSTILL = (
    "{used}% of the budget is used and the deliverables have not changed since {since}%. The files are graded as"
    " they stand when the budget ends. Put your results so far into the deliverables now: re-run your build"
    " script or edit the files in place. Then carry on, and update them again as results come in."
)


async def test_a_standstill_note_comes_when_the_deliverables_stop_changing(tmp_path, monkeypatch):
    monkeypatch.setenv("PLE_OFF", "escalate")  # the second note in a row would make the turns write-only
    a = tmp_path / "output" / "a.csv"
    seen = {}

    async def solve(session):
        await session.write_file(str(a), b"x\n1\n")
        await orchestrator.before_call(session, Spend(spent_usd=0.25))
        seen["quiet"] = await orchestrator.before_call(session, Spend(spent_usd=0.39))
        seen["note"] = await orchestrator.before_call(session, Spend(spent_usd=0.40))
        seen["wait"] = await orchestrator.before_call(session, Spend(spent_usd=0.45))
        seen["again"] = await orchestrator.before_call(session, Spend(spent_usd=0.50))
        seen["counts"] = events(session)

    await run(tmp_path, solve, f"Write `{a}`.")
    assert seen["quiet"] is None and seen["wait"] is None
    assert seen["note"] == STANDSTILL.format(used=40, since=25)
    assert seen["again"] == STANDSTILL.format(used=50, since=25)
    assert seen["counts"] == {"first-version": 1, "version": 1, "state": 1, "standstill": 2}


async def test_a_second_standstill_note_in_a_row_makes_the_turns_write_only(tmp_path):
    a = tmp_path / "output" / "a.csv"
    seen = {}

    async def solve(session):
        await session.write_file(str(a), b"x\n1\n")
        await orchestrator.before_call(session, Spend(spent_usd=0.25))
        seen["note"] = await orchestrator.before_call(session, Spend(spent_usd=0.40))
        seen["again"] = await orchestrator.before_call(session, Spend(spent_usd=0.50))
        seen["read"] = orchestrator.refusal(session, "read_file", {"path": "/w/in/spec.txt"})
        seen["write"] = orchestrator.refusal(session, "write_file", {"path": str(a)})
        await session.write_file(str(a), b"x\n1\n2\n")
        await orchestrator.before_call(session, Spend(spent_usd=0.51))
        seen["after"] = orchestrator.refusal(session, "read_file", {"path": "/w/in/spec.txt"})
        seen["counts"] = events(session)

    await run(tmp_path, solve, f"Write `{a}`.")
    assert seen["note"] == STANDSTILL.format(used=40, since=25)
    assert seen["again"] == STANDSTILL.format(used=50, since=25) + orchestrator.ESCALATED
    assert seen["read"] == orchestrator.WRITE_ONLY.format(since=50)
    assert seen["write"] is None and seen["after"] is None
    assert seen["counts"]["escalate"] == 3  # at 50%, refused read_file, ended (new version)


async def test_write_only_turns_let_through_deliverables_written_files_and_unknown_programs(tmp_path):
    a = tmp_path / "output" / "a.csv"
    seen = {}

    async def solve(session):
        await session.write_file(str(a), b"x\n1\n")
        await orchestrator.before_call(session, Spend(spent_usd=0.25))
        await orchestrator.before_call(session, Spend(spent_usd=0.40))
        await orchestrator.before_call(session, Spend(spent_usd=0.50))  # write-only from here
        orchestrator.refusal(session, "write_file", {"path": "/w/make_table.py"})
        seen["deliverable"] = orchestrator.refusal(session, "read_file", {"path": str(a)})
        seen["written"] = orchestrator.refusal(session, "read_file", {"path": "/w/make_table.py"})
        seen["program"] = orchestrator.refusal(session, "bash", {"command": "pdflatex sheet.tex"})
        seen["source"] = orchestrator.refusal(session, "read_file", {"path": "/w/in/spec.txt"})

    await run(tmp_path, solve, f"Write `{a}`.")
    assert seen["deliverable"] is None and seen["written"] is None and seen["program"] is None
    assert seen["source"] == orchestrator.WRITE_ONLY.format(since=50)


async def test_a_changed_deliverable_puts_the_standstill_note_off(tmp_path):
    a = tmp_path / "output" / "a.csv"
    seen = {}

    async def solve(session):
        await session.write_file(str(a), b"x\n1\n")
        await orchestrator.before_call(session, Spend(spent_usd=0.25))
        await session.write_file(str(a), b"x\n1\n2\n")
        seen["changed"] = await orchestrator.before_call(session, Spend(spent_usd=0.45))
        seen["quiet"] = await orchestrator.before_call(session, Spend(spent_usd=0.55))
        seen["note"] = await orchestrator.before_call(session, Spend(spent_usd=0.60))
        seen["counts"] = events(session)

    await run(tmp_path, solve, f"Write `{a}`.")
    assert seen["changed"] is None and seen["quiet"] is None
    assert seen["note"] == STANDSTILL.format(used=60, since=45)
    assert seen["counts"] == {"first-version": 1, "version": 2, "state": 1, "standstill": 1}


async def test_no_standstill_note_when_the_deliverables_cannot_be_read(tmp_path, monkeypatch):
    a = tmp_path / "output" / "a.csv"
    seen = {}

    async def unknown(session):
        return None

    async def solve(session):
        await session.write_file(str(a), b"x\n1\n")
        await orchestrator.before_call(session, Spend(spent_usd=0.25))
        monkeypatch.setattr(guard, "stamps", unknown)
        seen["note"] = await orchestrator.before_call(session, Spend(spent_usd=0.45))
        seen["counts"] = events(session)

    await run(tmp_path, solve, f"Write `{a}`.")
    assert seen["note"] is None
    assert "standstill" not in seen["counts"]


async def test_the_check_brief_says_when_the_deliverables_have_stood_still(tmp_path):
    a = tmp_path / "output" / "a.csv"
    seen = {}

    async def solve(session):
        await session.write_file(str(a), b"x\n1\n")
        await orchestrator.before_call(session, Spend(spent_usd=0.25))
        seen["check"] = await orchestrator.before_call(session, Spend(spent_usd=0.71))

    await run(tmp_path, solve, f"Write `{a}`.")
    assert seen["check"].startswith(
        "Stage 5, check (71% of the budget used). Stop adding scope. Open each deliverable and check it against"
        " the task's requirements; fix only what is wrong."
        " The deliverables have not changed since 25%: first put the results you have into them, in one step."
    )


async def test_the_check_brief_says_nothing_of_a_standstill_after_a_recent_change(tmp_path):
    a = tmp_path / "output" / "a.csv"
    seen = {}

    async def solve(session):
        await session.write_file(str(a), b"x\n1\n")
        await orchestrator.before_call(session, Spend(spent_usd=0.25))
        await session.write_file(str(a), b"x\n1\n2\n")
        await orchestrator.before_call(session, Spend(spent_usd=0.60))
        seen["check"] = await orchestrator.before_call(session, Spend(spent_usd=0.71))

    await run(tmp_path, solve, f"Write `{a}`.")
    assert "have not changed since" not in seen["check"]


async def test_the_issue_brief_says_when_the_deliverables_have_stood_still(tmp_path):
    a = tmp_path / "output" / "a.csv"
    seen = {}

    async def solve(session):
        await session.write_file(str(a), b"x\n1\n")
        await orchestrator.before_call(session, Spend(spent_usd=0.25))
        seen["issue"] = await orchestrator.before_call(session, Spend(spent_usd=0.87))

    await run(tmp_path, solve, f"Write `{a}`.")
    assert seen["issue"] == (
        "Stage 6, issue (87% of the budget used). The budget is almost spent, so start nothing new."
        f" Make sure every deliverable is at its path: {a}."
        " The files at the paths have not changed since 25%. If you hold better results, write them into the"
        " files now in one short step; if that step fails, leave the files as they are."
        " Then answer without calling a tool: your final summary."
    )


async def test_standstill_off_keeps_the_briefs_as_they_were_and_still_logs_versions(tmp_path, monkeypatch):
    monkeypatch.setenv("PLE_OFF", "standstill")
    a = tmp_path / "output" / "a.csv"
    seen = {}

    async def solve(session):
        seen["schedule"] = orchestrator.schedule_note(session, Spend(limit_usd=2.75))
        await session.write_file(str(a), b"x\n1\n")
        seen["compute"] = await orchestrator.before_call(session, Spend(spent_usd=0.25))
        seen["later"] = await orchestrator.before_call(session, Spend(spent_usd=0.45))
        seen["check"] = await orchestrator.before_call(session, Spend(spent_usd=0.71))
        seen["issue"] = await orchestrator.before_call(session, Spend(spent_usd=0.87))
        seen["counts"] = events(session)

    await run(tmp_path, solve, f"Write `{a}`.")
    assert "Keep the deliverables current" not in seen["schedule"]
    assert seen["compute"] == (
        "Stage 4, improve (25% of the budget used). A first version of every deliverable exists."
        " Improve the deliverables in place; do not start over."
        f" {LINES['calc']['compute']}"
    )
    assert seen["later"] is None
    assert "have not changed since" not in seen["check"] + seen["issue"]
    assert seen["counts"]["version"] == 1 and "standstill" not in seen["counts"]
    assert "skipped" not in seen["counts"]


async def test_no_stamps_are_read_when_neither_the_note_nor_the_log_wants_them(tmp_path, monkeypatch):
    monkeypatch.setenv("PLE_OFF", "standstill,trace")
    a = tmp_path / "output" / "a.csv"

    async def never(session):
        raise AssertionError("stamps read with nothing to use them")

    monkeypatch.setattr(guard, "stamps", never)
    seen = {}

    async def solve(session):
        await session.write_file(str(a), b"x\n1\n")
        seen["compute"] = await orchestrator.before_call(session, Spend(spent_usd=0.25))
        seen["later"] = await orchestrator.before_call(session, Spend(spent_usd=0.45))
        await orchestrator.last_look(session, Spend(spent_usd=0.96))

    await run(tmp_path, solve, f"Write `{a}`.")
    assert seen["compute"].startswith("Stage 4, improve (25% of the budget used).") and seen["later"] is None


async def test_the_schedule_says_to_keep_the_deliverables_current(tmp_path):
    a = tmp_path / "output" / "a.csv"
    seen = {}

    async def solve(session):
        seen["note"] = orchestrator.schedule_note(session, Spend(limit_usd=2.75))

    await run(tmp_path, solve, f"Write `{a}`.")
    assert (
        "your final summary.\nKeep the deliverables current: whenever you have a better result, put it into the"
        " files. The files are graded as they stand when the budget ends."
        f"\n{LINES['calc']['schedule']}"
        f"\nDeliverables: {a}"
    ) in seen["note"]


async def test_a_task_without_deliverables_reads_no_stamps(tmp_path, monkeypatch):
    async def never(session):
        raise AssertionError("stamps read without deliverables")

    monkeypatch.setattr(guard, "stamps", never)
    seen = {}

    async def solve(session):
        seen["schedule"] = orchestrator.schedule_note(session, Spend(limit_usd=2.75))
        seen["a"] = await orchestrator.before_call(session, Spend(spent_usd=0.45))
        seen["counts"] = events(session)

    await run(tmp_path, solve, "Summarise the project in your answer.")
    assert "skipped" not in seen["counts"]
    assert "Keep the deliverables current" not in seen["schedule"]
    assert seen["a"].startswith("Stage 3, first version (45% of the budget used).")
    assert "re-runnable" not in seen["a"]


async def test_time_alone_brings_the_standstill_note(tmp_path):
    a = tmp_path / "output" / "a.csv"
    seen = {}

    async def solve(session):
        free = Spend(limit_usd=None)
        await session.write_file(str(a), b"x\n1\n")
        session.deadline -= 250  # a quarter of the time gone
        await orchestrator.before_call(session, free)
        session.deadline -= 140
        seen["quiet"] = await orchestrator.before_call(session, free)
        session.deadline -= 20
        seen["note"] = await orchestrator.before_call(session, free)

    await run(tmp_path, solve, f"Write `{a}`.", agent_timeout_sec=1000)
    assert seen["quiet"] is None
    assert seen["note"] == STANDSTILL.format(used=41, since=25)


async def test_an_early_first_version_draws_no_note_as_compute_begins(tmp_path):
    a = tmp_path / "output" / "a.csv"
    seen = {}

    async def solve(session):
        await session.write_file(str(a), b"x\n1\n")
        await orchestrator.before_call(session, Spend(spent_usd=0.06))
        seen["improve"] = await orchestrator.before_call(session, Spend(spent_usd=0.21))
        seen["next"] = await orchestrator.before_call(session, Spend(spent_usd=0.22))
        seen["quiet"] = await orchestrator.before_call(session, Spend(spent_usd=0.35))
        seen["note"] = await orchestrator.before_call(session, Spend(spent_usd=0.36))

    await run(tmp_path, solve, f"Write `{a}`.")
    assert seen["improve"].startswith("Stage 4, improve (21% of the budget used).")
    assert seen["next"] is None and seen["quiet"] is None
    assert seen["note"] == STANDSTILL.format(used=36, since=6)


async def test_no_standstill_note_follows_a_return(tmp_path):
    a = tmp_path / "output" / "a.json"
    seen = {}

    async def solve(session):
        await session.write_file(str(a), b"{broken")
        await orchestrator.before_call(session, Spend(spent_usd=0.25))
        seen["check"] = await orchestrator.on_text(session, Spend(spent_usd=0.45))
        seen["qa"] = await orchestrator.on_text(session, Spend(spent_usd=0.46))
        seen["after"] = await orchestrator.before_call(session, Spend(spent_usd=0.47))
        seen["counts"] = events(session)

    await run(tmp_path, solve, f"Write `{a}`.")
    assert seen["qa"].startswith(QA) and seen["counts"]["return"] == 1
    assert seen["after"] is None
    assert "standstill" not in seen["counts"]


async def test_a_change_in_the_last_round_of_tools_is_logged_when_the_loop_ends(tmp_path):
    a = tmp_path / "output" / "a.csv"
    seen = {}

    async def solve(session):
        await session.write_file(str(a), b"x\n1\n")
        await orchestrator.before_call(session, Spend(spent_usd=0.25))
        await session.write_file(str(a), b"x\n1\n2\n")
        await orchestrator.last_look(session, Spend(spent_usd=0.96))
        await orchestrator.last_look(session, Spend(spent_usd=0.97))  # nothing new: no second line
        await trace.flush(session)
        seen["counts"] = events(session)

    result = await run(tmp_path, solve, f"Write `{a}`.")
    assert seen["counts"]["version"] == 2
    assert [line for line in result.logs if line.startswith("ple: version")] == [
        "ple: version: at 25%",
        "ple: version: at 96%",
    ]


async def test_a_first_version_written_in_the_last_round_is_logged_when_the_loop_ends(tmp_path):
    a = tmp_path / "output" / "a.csv"
    seen = {}

    async def solve(session):
        await orchestrator.before_call(session, Spend(spent_usd=0.90))
        await session.write_file(str(a), b"x\n1\n")
        await orchestrator.last_look(session, Spend(spent_usd=0.96))
        seen["counts"] = events(session)

    await run(tmp_path, solve, f"Write `{a}`.")
    assert (seen["counts"]["first-version"], seen["counts"]["version"]) == (1, 1)


async def test_the_last_look_never_raises_and_is_skipped_once_time_is_up(tmp_path, monkeypatch):
    a = tmp_path / "output" / "a.csv"
    seen = {}

    async def broken(session):
        raise RuntimeError("container went away")

    async def solve(session):
        await session.write_file(str(a), b"x\n1\n")
        await orchestrator.before_call(session, Spend(spent_usd=0.25))
        monkeypatch.setattr(orchestrator, "_see", broken)
        await orchestrator.last_look(session, Spend(spent_usd=0.96))

        async def never(session):
            raise AssertionError("looked after time was up")

        monkeypatch.setattr(guard, "stamps", never)
        session.cancelled.set()
        await orchestrator.last_look(session, Spend(spent_usd=0.97))
        session.cancelled.clear()
        seen["counts"] = events(session)

    await run(tmp_path, solve, f"Write `{a}`.")
    assert seen["counts"]["version"] == 1


async def test_a_brief_claims_no_standstill_when_the_deliverables_could_not_be_read(tmp_path, monkeypatch):
    a = tmp_path / "output" / "a.csv"
    seen = {}

    async def unknown(session):
        return None

    async def solve(session):
        await session.write_file(str(a), b"x\n1\n")
        await orchestrator.before_call(session, Spend(spent_usd=0.25))
        monkeypatch.setattr(guard, "stamps", unknown)
        seen["check"] = await orchestrator.before_call(session, Spend(spent_usd=0.71))

    await run(tmp_path, solve, f"Write `{a}`.")
    assert seen["check"].startswith("Stage 5, check (71% of the budget used).")
    assert "have not changed since" not in seen["check"]


# --- what the request for the final summary is told ---


async def test_the_summary_note_names_what_was_never_written(tmp_path):
    a, b = tmp_path / "output" / "a.csv", tmp_path / "output" / "b.json"
    seen = {}

    async def solve(session):
        await session.write_file(str(a), b"x\n1\n")
        seen["note"] = await orchestrator.summary_note(session)
        seen["events"] = events(session)

    await run(tmp_path, solve, f"Write `{a}` and `{b}`.")
    assert seen["note"] == orchestrator.NOT_WRITTEN.format(missing=b)
    assert seen["note"].startswith(" These deliverables were not written: ")
    assert seen["events"] == {"summary-missing": 1}


async def test_no_summary_note_when_too_little_time_is_left_to_look(tmp_path):
    a = tmp_path / "output" / "a.csv"
    seen = {}

    async def solve(session):
        seen["note"] = await orchestrator.summary_note(session)

    await run(tmp_path, solve, f"Write `{a}`.", agent_timeout_sec=guard.NUDGE_MIN_SEC)
    assert seen["note"] == ""


async def test_the_summary_note_never_raises(tmp_path, monkeypatch):
    a = tmp_path / "output" / "a.csv"
    seen = {}

    async def broken(session):
        raise RuntimeError("the container went away")

    async def solve(session):
        monkeypatch.setattr(guard, "missing_deliverables", broken)
        seen["note"] = await orchestrator.summary_note(session)
        seen["events"] = events(session)

    await run(tmp_path, solve, f"Write `{a}`.")
    assert seen["note"] == "" and seen["events"] == {"skipped": 1}


def test_a_brief_joins_a_page_image_message_as_text():
    images = {"role": "user", "content": [{"type": "text", "text": "Page images you asked for:"}]}
    messages = [
        {"role": "system", "content": "s"},
        {"role": "user", "content": "u"},
        {"role": "tool", "content": "t"},
        images,
    ]
    orchestrator.deliver(messages, "Stage 3.")
    assert len(messages) == 4 and messages[-1]["content"][-1] == {"type": "text", "text": "Stage 3."}


async def test_review_brief_once_and_only_for_memos(tmp_path):
    memo = tmp_path / "output" / "memo.md"
    table = tmp_path / "output" / "loads.csv"
    seen = {}

    async def solve(session):
        await session.write_file(str(memo), b"# Memo\n\nThe slab works.\n")
        await session.write_file(str(table), b"load,kw\nA,1\n")
        seen["check"] = await orchestrator.before_call(session, Spend(spent_usd=0.72))
        seen["later"] = await orchestrator.before_call(session, Spend(spent_usd=0.80))
        seen["counts"] = events(session)

    await run(tmp_path, solve, f"Write `{memo}` and `{table}`.")
    assert orchestrator.REVIEW.format(memos=str(memo)) in seen["check"]
    assert seen["counts"]["review"] == 1
    assert "senior engineer" not in (seen["later"] or "")


async def test_no_review_without_a_memo(tmp_path):
    table = tmp_path / "output" / "loads.csv"
    seen = {}

    async def solve(session):
        await session.write_file(str(table), b"load,kw\nA,1\n")
        seen["check"] = await orchestrator.before_call(session, Spend(spent_usd=0.72))

    await run(tmp_path, solve, f"Write `{table}`.")
    assert "senior engineer" not in seen["check"]


async def test_review_follows_its_switch(tmp_path, monkeypatch):
    monkeypatch.setenv("PLE_OFF", "review")
    memo = tmp_path / "output" / "memo.md"
    seen = {}

    async def solve(session):
        await session.write_file(str(memo), b"# Memo\n\nThe slab works.\n")
        seen["check"] = await orchestrator.before_call(session, Spend(spent_usd=0.72))
        seen["counts"] = events(session)

    await run(tmp_path, solve, f"Write `{memo}`.")
    assert seen["check"] == (
        "Stage 5, check (72% of the budget used). Stop adding scope. Open each deliverable and check it against"
        " the task's requirements; fix only what is wrong."
        f" {LINES['memo']['check']}"
    )
    assert "review" not in seen["counts"]


async def plateau_notes(tmp_path, monkeypatch, values):
    from ple import domain

    tools = tmp_path / "tools"
    tools.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("PLE_TOOLS_DIR", str(tools))
    entries = [
        {"check": "objective", "passed": None, "objective": "duct cost", "value": v, "sense": "min"} for v in values
    ]
    seen = []

    async def solve(session):
        domain.set_tools(session, ("ple_checks",))
        await orchestrator.before_call(session, Spend(spent_usd=0.30))  # the first-version brief
        note = None
        logged = ""
        for i, entry in enumerate(entries):  # one pass logged between two model calls
            logged += json.dumps(entry) + "\n"
            (tools / "checks.jsonl").write_text(logged)
            note = await orchestrator.before_call(session, Spend(spent_usd=0.31 + i / 1000))
        seen.append(note)
        seen.append(await orchestrator.before_call(session, Spend(spent_usd=0.32)))

    await run(tmp_path, solve, "Find the cheapest duct layout and give it in your final message.")
    return seen


async def test_a_flat_objective_gets_one_stop_note(tmp_path, monkeypatch):
    seen = await plateau_notes(tmp_path, monkeypatch, [120.0, 119.9, 119.8, 119.7])
    assert seen == [
        (
            "The objective duct cost improved less than 1% over the last 3 passes (119.9, 119.8, 119.7); stop"
            " refining it, put the best result in the deliverables and check it."
        ),
        None,
    ]


async def test_plateau_follows_its_switch(tmp_path, monkeypatch):
    assert (await plateau_notes(tmp_path / "on", monkeypatch, [120.0, 119.9, 119.8, 119.7]))[0]
    monkeypatch.setenv("PLE_OFF", "plateau")
    assert await plateau_notes(tmp_path / "off", monkeypatch, [120.0, 119.9, 119.8, 119.7]) == [None, None]


async def closure_notes(tmp_path, monkeypatch, outcome, values=()):
    from ple import domain

    tools = tmp_path / "tools"
    tools.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("PLE_TOOLS_DIR", str(tools))
    seen = []

    async def solve(session):
        domain.set_tools(session, ("ple_checks",))
        await domain.call(session, "requirement", {"id": "R1", "text": "duct drop", "limit": "<= 3 %"})
        req = domain.state_for(session).reqs.get("R1")
        req.outcome, req.failing = outcome, "" if outcome == "met" else "4.1 % at branch B"
        await orchestrator.before_call(session, Spend(spent_usd=0.30))  # the first-version brief
        logged, note = "", None
        for i, v in enumerate(values):
            entry = {"check": "objective", "passed": None, "objective": "duct cost", "value": v, "sense": "min"}
            logged += json.dumps(entry) + "\n"
            (tools / "checks.jsonl").write_text(logged)
            note = await orchestrator.before_call(session, Spend(spent_usd=0.31 + i / 1000))
        if values:
            seen.append(note)
        seen.append(await orchestrator.before_call(session, Spend(spent_usd=0.32)))
        seen.append(await orchestrator.before_call(session, Spend(spent_usd=0.33)))

    await run(tmp_path, solve, "Find the cheapest duct layout and give it in your final message.")
    return seen


async def test_plateau_note_names_failing_hard_requirements(tmp_path, monkeypatch):
    flat = [120.0, 119.9, 119.8, 119.7]
    note = (await closure_notes(tmp_path / "on", monkeypatch, "not met", flat))[0]
    assert note.startswith("The objective duct cost improved less than 1% over the last 3 passes")
    assert "R1 not met (4.1 % at branch B)" in note and "stop refining it, put the best" not in note
    monkeypatch.setenv("PLE_OFF", "closure")
    off = (await closure_notes(tmp_path / "off", monkeypatch, "not met", flat))[0]
    assert off.endswith("stop refining it, put the best result in the deliverables and check it.")


async def test_closure_reached_gets_one_stop_note(tmp_path, monkeypatch):
    assert await closure_notes(tmp_path / "on", monkeypatch, "met") == [orchestrator.CLOSED, None]
    assert await closure_notes(tmp_path / "open", monkeypatch, "not met") == [None, None]
    monkeypatch.setenv("PLE_OFF", "closure")
    assert await closure_notes(tmp_path / "off", monkeypatch, "met") == [None, None]


async def test_closure_note_waits_for_the_deliverables_and_leaves_memos_out(tmp_path, monkeypatch):
    from ple import domain

    tools = tmp_path / "tools"
    tools.mkdir(parents=True)
    monkeypatch.setenv("PLE_TOOLS_DIR", str(tools))
    seen = {}
    for name, ask in (("sizes.csv", "Write the duct sizes to `{}`."), ("memo.md", "Write a design memo to `{}`.")):
        out = tmp_path / name.split(".")[0] / "output" / name
        notes = seen[name] = []

        async def solve(session, out=out, notes=notes):
            domain.set_tools(session, ("ple_checks",))
            await domain.call(session, "requirement", {"id": "R1", "text": "duct drop", "limit": "<= 3 %"})
            domain.state_for(session).reqs.get("R1").outcome = "met"
            for i in range(3):
                notes.append(await orchestrator.before_call(session, Spend(spent_usd=0.30 + i / 100)))
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text("a\n1\n")
            for i in range(3):
                notes.append(await orchestrator.before_call(session, Spend(spent_usd=0.40 + i / 100)))

        await run(tmp_path / name.split(".")[0], solve, ask.format(out))
    assert orchestrator.CLOSED not in seen["sizes.csv"][:3] and seen["sizes.csv"][3:].count(orchestrator.CLOSED) == 1
    assert orchestrator.CLOSED not in seen["memo.md"]


async def test_the_stop_note_follows_an_open_plateau_once_the_requirements_pass(tmp_path, monkeypatch):
    from ple import domain

    tools = tmp_path / "tools"
    tools.mkdir(parents=True)
    monkeypatch.setenv("PLE_TOOLS_DIR", str(tools))
    seen = []

    async def solve(session):
        domain.set_tools(session, ("ple_checks",))
        await domain.call(session, "requirement", {"id": "R1", "text": "duct drop", "limit": "<= 3 %"})
        req = domain.state_for(session).reqs.get("R1")
        req.outcome, req.failing = "not met", "4.1 % at branch B"
        await orchestrator.before_call(session, Spend(spent_usd=0.30))
        logged = ""
        for i, v in enumerate([120.0, 119.9, 119.8, 119.7]):
            entry = {"check": "objective", "passed": None, "objective": "duct cost", "value": v, "sense": "min"}
            logged += json.dumps(entry) + "\n"
            (tools / "checks.jsonl").write_text(logged)
            note = await orchestrator.before_call(session, Spend(spent_usd=0.31 + i / 1000))
        seen.append(note)
        req.outcome, req.failing = "met", ""
        seen.append(await orchestrator.before_call(session, Spend(spent_usd=0.33)))
        seen.append(await orchestrator.before_call(session, Spend(spent_usd=0.34)))

    await run(tmp_path, solve, "Find the cheapest duct layout and give it in your final message.")
    assert "R1 not met" in seen[0]
    assert seen[1] == orchestrator.CLOSED and seen[2] is None
