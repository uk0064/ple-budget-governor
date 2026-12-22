"""The independent check in whole trials, with the switches the entry ships plus `independent`: a second
conversation opens on the finished work, corrects it, and its answer is the trial's final message.

The scripted model is priced at US$3.00 per million input tokens, so with a US$1.00 cap a turn that reports
40,000 prompt tokens spends 12% of it. The first conversation may use 75% of the cap."""

import asyncio
import itertools
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml

import taskbridge
from devtools.fake_eval.mcp_stub import StubMCPServer
from eval import report
from ple import closing, independent, keepreads, orchestrator, trace
from ple.audit import AuditLine
from tests.sse import chat_sse
from tests.test_e2e_guard import run_scripted, write
from tests.test_e2e_states import CAP, bash, first_user, last_tool, last_user

SHIPPED_OFF = yaml.safe_load(Path("submission.yaml").read_text())["env"]["PLE_OFF"].split(",")
CHECKER = "you are its independent checker"
REFUSED = (400, b'{"error": {"message": "the request is not valid"}}')


def off(*on: str) -> str:
    return ",".join(s for s in SHIPPED_OFF if s not in ("independent", *on))


async def trial(tmp_path, turns, name="memo.md", on=(), **kwargs):
    target = tmp_path / "work" / "output" / name
    env = {**CAP, "PLE_OFF": off(*on), **kwargs.pop("env", {})}
    made = turns(target)
    result, model, log = await run_scripted(
        tmp_path, made, f"Write your memo to `{target}`.", env=env, check=True, **kwargs
    )
    return result, model, log, target


def lines(result, kind: str) -> list[str]:
    return [line for line in result.logs if line.startswith(f"ple: {kind}")]


def checked_twice(target):
    return [
        write(target, "# QX memo\n\nThe pump passes.\n"),
        chat_sse(text="first summary"),
        write(target, "# QX memo\n\nThe pump passes once the test is on file.\n"),
        chat_sse(text="second summary"),
    ]


async def test_a_second_conversation_corrects_the_work_and_answers(tmp_path):
    result, model, _, target = await trial(tmp_path, checked_twice)
    assert len(model.requests) == 4
    opened = model.requests[2]["messages"]
    assert [m["role"] for m in opened] == ["system", "user"]
    assert opened[0] == model.requests[0]["messages"][0]  # the same tools and rules as the first conversation
    assert CHECKER in opened[1]["content"] and "Write your memo to" in opened[1]["content"]
    assert "The pump passes." in opened[1]["content"] and "first summary" in opened[1]["content"]
    assert "How this task is run" not in opened[1]["content"]  # the first one's schedule
    assert "project's apps" not in opened[1]["content"]  # the task offers none
    assert "once the test is on file" in target.read_text()
    assert result.ended_by == "done" and result.final_message.startswith("second summary")
    assert lines(result, "independent: started at $0.00 of $1.00, 1 deliverables, 0 registers")
    assert len(lines(result, "version:")) == 2


async def test_a_task_with_apps_has_the_check_mind_what_was_done_there(tmp_path):
    with StubMCPServer() as app:
        _, model, _, _ = await trial(tmp_path, checked_twice, mcp_servers=[app.descriptor()])
    assert "What was already done in the project's apps stands" in first_user(model.requests[2])


async def test_the_first_conversation_is_told_of_its_own_share(tmp_path):
    _, model, _, _ = await trial(tmp_path, checked_twice)
    assert "You have US$0.75 of model spend and about 5 minutes." in first_user(model.requests[0])
    assert "You have US$0.25 of model spend and about 1 minute" in first_user(model.requests[2])


async def test_the_first_conversation_stops_at_its_share_and_the_check_follows(tmp_path):
    def turns(target):
        spent = chat_sse(
            tool_call=("write_file", {"path": str(target), "content": "# QX memo\n\nDraft.\n"}), usage=(240_000, 0, 0)
        )
        return [spent, chat_sse(text="cut short"), chat_sse(text="second summary")]

    result, model, _, _ = await trial(tmp_path, turns)
    assert len(model.requests) == 3
    assert model.requests[1]["tool_choice"] == "auto"  # the summary call keeps the prompt cache
    assert independent.NOT_DONE in last_user(model.requests[1])
    assert "cut short" in first_user(model.requests[2])
    assert "was stopped before the end" in first_user(model.requests[2])
    assert "ple: this conversation's share is used: $0.72 of $0.75" in result.logs
    assert not [line for line in result.logs if report.CAP_LINE in line]
    assert result.final_message.startswith("second summary")


async def test_work_that_was_never_written_is_asked_for_first(tmp_path):
    def turns(target):
        return [
            bash((240_000, 0, 0)),
            chat_sse(text="nothing done"),
            write(target, "# QX memo\n\nThe pump passes.\n"),
            chat_sse(text="second summary"),
        ]

    result, model, _, target = await trial(tmp_path, turns)
    assert f"- {target}: not written yet. Write it first, complete." in first_user(model.requests[2])
    assert "The pump passes." in target.read_text()
    assert lines(result, "first-version: at")
    assert result.final_message.startswith("second summary")


async def test_a_check_that_fails_leaves_the_first_summary(tmp_path):
    def turns(target):
        return [write(target, "# QX memo\n"), chat_sse(text="first summary"), REFUSED]

    result, _, _, target = await trial(tmp_path, turns)
    assert result.ended_by == "done"
    assert result.final_message.startswith("first summary")
    assert "stopped early" not in result.final_message
    assert target.read_text() == "# QX memo\n"
    assert lines(result, "skipped: independent check")


async def test_the_first_summary_outlives_a_remark_beside_a_tool_call(tmp_path):
    def turns(target):
        remark = chat_sse(tool_call=("bash", {"command": "true"}), say="Let me look at the pump curve.")
        return [write(target, "# QX memo\n"), chat_sse(text="first summary"), remark, REFUSED]

    result, _, _, _ = await trial(tmp_path, turns)
    assert result.final_message.startswith("first summary")


async def test_the_check_ends_inside_the_cap_with_its_own_summary(tmp_path):
    def turns(target):
        return [
            write(target, "# QX memo\n\nDraft.\n"),
            chat_sse(text="first summary"),
            bash((65_000, 0, 0)),
            bash((20_000, 0, 0)),
            chat_sse(text="summary at the end"),
        ]

    result, model, _, _ = await trial(tmp_path, turns)
    assert "78% of the budget for this check is used. Put the corrections you have settled" in last_tool(
        model.requests[3]
    )
    assert len([r for r in model.requests if "budget for this check" in str(r["messages"][-1]["content"])]) == 1
    assert result.final_message.startswith("summary at the end")
    assert "ple: this conversation's share is used: $0.26 of $0.25" in result.logs


async def test_the_check_gets_no_stage_briefs(tmp_path):
    def turns(target):
        return [
            write(target, "# QX memo\n\nDraft.\n"),
            chat_sse(text="first summary"),
            *[bash((12_000, 0, 0)) for _ in range(4)],
            chat_sse(text="second summary"),
        ]

    result, model, _, _ = await trial(tmp_path, turns)
    said = "\n".join(str(m["content"]) for m in model.requests[-1]["messages"][2:])
    assert "Stage " not in said and "have not changed" not in said
    assert "\n[14% of the budget used]" in last_tool(model.requests[3])  # of the check's own share
    assert not lines(result, "standstill")


async def test_files_the_check_leaves_broken_come_back_once(tmp_path):
    def turns(target):
        broken = chat_sse(tool_call=("bash", {"command": f"printf '{{broken' > {target}"}))
        return [
            write(target, '{"a": 1}'),
            chat_sse(text="first summary"),
            broken,
            chat_sse(text="second summary"),
            write(target, '{"a": 2}'),
            chat_sse(text="third summary"),
        ]

    result, model, _, target = await trial(tmp_path, turns, name="r.json")
    assert "these deliverables need attention" in str(model.requests[4]["messages"][-1]["content"])
    assert target.read_text() == '{"a": 2}'
    assert result.final_message.startswith("third summary")


async def test_a_version_written_in_the_last_round_belongs_to_the_first_conversation(tmp_path):
    def turns(target):
        late = {"path": str(target), "content": "# QX memo\n\nDraft.\n"}
        spent = chat_sse(tool_call=("write_file", late), usage=(240_000, 0, 0))
        corrected = write(target, "# QX memo\n\nChecked.\n")
        return [spent, chat_sse(text="cut short"), corrected, bash((10_000, 0, 0)), chat_sse(text="second summary")]

    result, _, _, _ = await trial(tmp_path, turns)
    assert lines(result, "first-version: at") == ["ple: first-version: at 72%"]  # of the whole trial's budget
    assert lines(result, "version: at") == ["ple: version: at 72%", "ple: version: at 72%"]
    kinds = ("first-version", "version", "independent: started")
    told = [kind for line in result.logs for kind in kinds if line.startswith(f"ple: {kind}")]
    assert told == ["first-version", "version", "independent: started", "version"]


async def test_the_check_keeps_the_margin_a_trial_has_before_its_cap(tmp_path):
    over = {}
    for check in (True, False):
        folder = tmp_path / str(check)
        folder.mkdir()
        target, count = folder / "work" / "output" / "memo.md", itertools.count()

        def reply(request, target=target, count=count):  # US$0.06 a call; answers only when told to stop
            if "Stop working now" in str(request["messages"][-1]["content"]):
                return chat_sse(text="a closing summary", usage=(20_000, 0, 0))
            args = {"path": str(target), "content": f"# QX memo {next(count)}\n"}
            return chat_sse(tool_call=("write_file", args), usage=(20_000, 0, 0))

        result, _, _ = await run_scripted(
            folder, [reply] * 40, f"Write `{target}`.", env={**CAP, "PLE_OFF": off()}, check=check
        )
        seen = report._from_log(result.logs)
        assert seen["capped"]
        over[check] = seen["over_cap_usd"]
    assert over == {True: 0.02, False: 0.02}


async def test_no_check_without_enough_left(tmp_path):
    def turns(target):
        spent = chat_sse(tool_call=("write_file", {"path": str(target), "content": "# QX\n"}), usage=(310_000, 0, 0))
        return [spent, chat_sse(text="first summary")]

    result, model, _, _ = await trial(tmp_path, turns)
    assert len(model.requests) == 2
    assert result.final_message.startswith("first summary")
    assert "ple: independent: skipped: 6% of the cap left" in result.logs


async def test_without_a_cap_the_check_still_runs(tmp_path):
    result, model, _, _ = await trial(tmp_path, checked_twice, env={"TOKEN_BUDGET": "0"})
    assert len(model.requests) == 4
    assert "You have about 1 minute" in first_user(model.requests[2])
    assert result.final_message.startswith("second summary")


async def test_a_task_without_deliverables_keeps_its_whole_budget(tmp_path):
    turns = [chat_sse(text="The answer is 42.")]
    result, model, _ = await run_scripted(
        tmp_path, turns, "Answer in your final message.", env={**CAP, "PLE_OFF": off()}, check=True
    )
    assert "You have US$1.00 of model spend" in first_user(model.requests[0])
    assert len(model.requests) == 1 and result.final_message.startswith("The answer is 42.")


async def test_a_stage_level_run_is_not_checked(tmp_path):
    def turns(target):
        return [write(target, "# QX memo\n"), chat_sse(text="first summary"), chat_sse(text="stopped")]

    _, model, _, _ = await trial(tmp_path, turns, env={"PLE_STOP_AFTER": "compute"})
    assert not [r for r in model.requests if CHECKER in first_user(r)]
    assert "You have US$1.00 of model spend" in first_user(model.requests[0])


async def test_a_failed_call_in_the_check_goes_back_to_its_opening(tmp_path):
    def turns(target):
        first = checked_twice(target)
        return [*first[:2], REFUSED, *first[2:]]

    result, model, _, target = await trial(tmp_path, turns, on=("rollback",))
    again = model.requests[-2]["messages"]
    assert CHECKER in again[1]["content"] and "A model call failed" in str(again[-1]["content"])
    assert "once the test is on file" in target.read_text()
    assert result.final_message.startswith("second summary")


async def test_a_trial_too_short_for_a_check_says_so(tmp_path):
    def turns(target):
        return [write(target, "# QX memo\n"), chat_sse(text="first summary")]

    result, model, _, _ = await trial(tmp_path, turns, agent_timeout_sec=60)
    assert len(model.requests) == 2 and result.final_message.startswith("first summary")
    assert [line for line in lines(result, "independent: skipped: ") if line.endswith(" s left")]


@pytest.mark.parametrize("name", ["guard", "states"])
async def test_without_the_guard_or_the_states_there_is_one_conversation(tmp_path, name):
    target = tmp_path / "work" / "output" / "memo.md"
    turns = [write(target, "# QX memo\n"), chat_sse(text="first summary")]
    env = {**CAP, "PLE_OFF": f"{off()},{name}"}
    result, model, _ = await run_scripted(tmp_path, turns, f"Write `{target}`.", env=env, check=True)
    assert len(model.requests) == 2 and result.final_message.startswith("first summary")


class Session:
    """A session with a clock the test sets, for what a real trial would need minutes to reach."""

    def __init__(self, left=None, total=None):
        self.left, self.final_message, self.cancelled = left, "", asyncio.Event()
        self.limits = {"agent_timeout_sec": total}

    def time_left(self):
        return self.left


class Spend:
    def __init__(self, spent=0.0, limit=None):
        self.spent_usd, self.limit_usd, self.priced = spent, limit, limit is not None

    def exhausted(self):
        return self.limit_usd is not None and self.spent_usd >= 0.9 * self.limit_usd


def conversation(monkeypatch, session, **kwargs) -> orchestrator.Run:
    run = orchestrator.Run(total_sec=1000.0, **kwargs)
    orchestrator._runs[session] = run
    monkeypatch.setattr(orchestrator.guard, "state_for", lambda s: object())
    monkeypatch.setattr(orchestrator, "_paths", lambda s: [])
    return run


def test_a_window_without_a_budget_divides_nothing():
    run = orchestrator.Run(window=orchestrator.Window(sec_to=10.0))
    assert orchestrator._used(Session(), run, Spend()) is None


def test_the_first_conversation_also_stops_at_its_share_of_the_time(monkeypatch):
    session = Session(left=260.0)
    conversation(monkeypatch, session, window=orchestrator.Window(sec_to=750.0))
    assert not orchestrator.out_of_budget(session, Spend())
    session.left = 240.0
    assert orchestrator.out_of_budget(session, Spend())
    assert orchestrator.at_cap(session, Spend())
    said = orchestrator.stop_line(session, Spend())
    assert said == "ple: this conversation's share of the time is used"
    assert report.CAP_LINE not in said


def test_the_check_ends_where_the_trial_s_own_stop_is(monkeypatch):
    session = Session(left=600.0)
    run = conversation(monkeypatch, session)
    late = orchestrator._check_window(session, run, Spend(0.77, 1.0))
    assert (late.spend_from, round(late.spend_to, 6)) == (0.77, 0.95)
    early = orchestrator._check_window(session, run, Spend(0.40, 1.0))
    assert round(early.spend_to, 6) == 0.65
    run.window, run.checking = late, True
    assert orchestrator.stop_line(session, Spend(0.94, 1.0)) == "ple: spend cap reached: $0.94 of $1.00"
    run.window = early
    assert orchestrator.stop_line(session, Spend(0.64, 1.0)).startswith("ple: this conversation's share is used")


def test_a_stop_says_what_ran_out(monkeypatch):
    session = Session(left=240.0)
    conversation(monkeypatch, session, window=orchestrator.Window(spend_to=0.75, sec_to=750.0))
    spend = Spend(0.10, 1.0)
    assert orchestrator.out_of_budget(session, spend)
    assert orchestrator.stop_line(session, spend) == "ple: this conversation's share of the time is used"
    assert orchestrator.stop_reason(session) == "The time for this part of the work is up."
    conversation(monkeypatch, session, window=orchestrator.Window(spend_to=0.75, sec_to=900.0))
    assert orchestrator.out_of_budget(session, Spend(0.74, 1.0))
    assert orchestrator.stop_reason(session) == "This task's spending limit is almost reached."
    assert orchestrator.stop_reason(Session()) == "This task's spending limit is almost reached."


def test_the_trial_s_own_end_is_left_to_the_loop(monkeypatch):
    session = Session(left=1.0)
    conversation(monkeypatch, session)
    assert not orchestrator.out_of_budget(session, Spend())
    assert orchestrator.stop_line(session, Spend(0.96, 1.0)) == "ple: spend cap reached: $0.96 of $1.00"


async def test_the_first_summary_is_what_a_failed_closing_call_falls_back_to(monkeypatch):
    session = Session(left=100.0)
    conversation(monkeypatch, session, checking=True, summary="first summary")
    session.final_message = "Let me look at the pump curve."
    await orchestrator.summary_note(session)
    assert session.final_message == "first summary"


class Agent:
    finish_margin = 180

    def __init__(self, session, spend, answer):
        self.session, self.spend, self.answer = session, spend, answer
        self.messages, self.prompt_tokens = [{"role": "system", "content": "rules"}], 80_000

    async def run(self):
        return self.answer


@pytest.fixture
def opening(monkeypatch):
    """A session and an agent at the end of a first conversation, with the container stood in for."""
    session = Session(left=900.0, total=1000.0)
    session.instruction = "Write the QX memo to `/app/memo.md`."
    conversation(monkeypatch, session, to_check=True)
    monkeypatch.setattr(orchestrator, "_paths", lambda s: ["/app/memo.md"])

    def answers(value):
        async def answer(*args, **kwargs):
            return value

        return answer

    monkeypatch.setattr(orchestrator.guard, "read_back", answers([AuditLine("/app/memo.md", "ok", "text: 4 lines")]))
    monkeypatch.setattr(orchestrator.guard, "stamps", answers({"/app/memo.md": ("file", 10, "1")}))
    monkeypatch.setattr(orchestrator.guard, "keep_copies", answers({"/app/memo.md": "/tmp/copy"}))
    monkeypatch.setattr(orchestrator.domain, "deliverable_texts", answers({"/app/memo.md": "The QX pump passes."}))
    return session, Agent(session, Spend(0.2, 1.0), "first summary")


async def test_the_check_starts_with_nothing_of_the_first_conversation_s(opening, monkeypatch):
    session, agent = opening
    closing.settle(agent, False)  # a compaction that changed nothing holds the next one back
    trace.usage(session, 80_000, 0, 79_000)
    state = keepreads._kept.setdefault(session, keepreads._Kept(saved={"call_1"}, lines=["- old"], used=9, files=2))
    stubs = SimpleNamespace(probe=None, stubs={"/app/memo.md": None})
    monkeypatch.setitem(orchestrator.guard._states, session, stubs)
    assert closing.waits(agent)
    assert await orchestrator._open_check(session, agent, "first summary")
    assert agent.prompt_tokens == 0 and not closing.waits(agent)
    assert trace._for(session).last_prompt is None
    assert (state.saved, state.lines, state.used, state.files) == (set(), [], 9, 2)
    (_, message) = orchestrator.restore(session, [])
    assert "The QX pump passes." in message["content"] and "placeholder" not in message["content"]


async def test_the_check_opens_without_the_texts_when_reading_them_takes_too_long(opening, monkeypatch):
    session, agent = opening

    async def slow(*args):
        await asyncio.sleep(60)

    monkeypatch.setattr(orchestrator.domain, "deliverable_texts", slow)
    monkeypatch.setattr(orchestrator, "TEXTS_SEC", 0.05)
    assert await orchestrator._open_check(session, agent, "first summary")
    (_, message) = orchestrator.restore(session, [])
    assert "- /app/memo.md: text: 4 lines" in message["content"]


async def test_the_time_is_looked_at_again_after_the_opening_steps(opening, monkeypatch):
    session, agent = opening
    monkeypatch.setitem(orchestrator._margins, session, 180.0)
    session.left, dropped = 310.0, []

    async def slow(*args):  # copying took a while
        session.left = 250.0
        return {"/app/memo.md": "/tmp/copy"}

    async def drop(session, kept):
        dropped.append(kept)

    monkeypatch.setattr(orchestrator.guard, "keep_copies", slow)
    monkeypatch.setattr(orchestrator.guard, "drop_copies", drop)
    assert not await orchestrator._open_check(session, agent, "first summary")
    assert not orchestrator._runs[session].checking and dropped == [{"/app/memo.md": "/tmp/copy"}]


@pytest.mark.parametrize(
    ("total", "room"), [(300.0, False), (1600.0, False), (1700.0, True), (21600.0, True), (None, False)]
)
async def test_a_trial_too_short_for_a_check_after_its_share_keeps_its_time(monkeypatch, total, room):
    session = Session(left=total, total=total)
    monkeypatch.setattr(orchestrator.guard, "state_for", lambda s: object())
    monkeypatch.setattr(orchestrator, "_paths", lambda s: ["/app/memo.md"])
    monkeypatch.setenv("PLE_OFF", "")
    orchestrator._leave_room(session, Agent(session, Spend(0.0, 1.0), ""))
    run = orchestrator._runs[session]
    assert run.to_check and run.window.spend_to == 0.75  # work that ends early is still checked
    assert run.window.sec_to == (0.75 * total if room else None)


async def test_there_is_no_check_of_files_that_could_not_be_copied(opening, monkeypatch):
    session, agent = opening

    async def nothing(*args):
        return {}

    monkeypatch.setattr(orchestrator.guard, "keep_copies", nothing)
    assert not await orchestrator._open_check(session, agent, "first summary")
    assert not orchestrator._runs[session].checking


async def test_the_check_is_told_to_finish_once(monkeypatch):
    session = Session(left=900.0)
    conversation(monkeypatch, session, checking=True, first_version=True, window=orchestrator.Window(0.7, 0.9))
    said = [await orchestrator.before_call(session, Spend(spent, 1.0)) for spent in (0.80, 0.86, 0.87, 0.88)]
    assert [bool(note) for note in said] == [False, True, False, False]


async def test_a_cancel_as_the_check_opens_keeps_the_first_summary(monkeypatch):
    session = Session(left=900.0)
    conversation(monkeypatch, session)
    monkeypatch.setattr(orchestrator, "_paths", lambda s: ["/app/memo.md"])

    async def cancelled(s):
        raise taskbridge.Cancelled()

    monkeypatch.setattr(orchestrator.guard, "read_back", cancelled)
    session.final_message = "Let me look at the pump curve."
    with pytest.raises(taskbridge.Cancelled):
        await orchestrator.checked(session, Agent(session, Spend(0.2, 1.0), "first summary"))
    assert session.final_message == "first summary"
