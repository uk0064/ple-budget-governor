"""How the independent check may end: whatever stops it, the trial keeps the work that was complete before it, and
its final message says no less than the first summary did."""

import asyncio

import pytest

import taskbridge
from ple import independent, orchestrator
from ple.safekeep import Put
from tests.sse import chat_sse
from tests.test_e2e_guard import run_scripted, write
from tests.test_e2e_independent import REFUSED, Session, Spend, conversation, lines, off, trial
from tests.test_e2e_states import CAP, last_user

WHOLE = "# QX memo\n\n" + "The pump passes at its duty point.\n" * 40


def sh(command, usage=(0, 0, 0)):
    return chat_sse(tool_call=("bash", {"command": command}), usage=usage)


@pytest.mark.parametrize("how", ["rm {t}", "rm -r $(dirname {t})", ": > {t}", "printf '# QX memo, rev' > {t}"])
@pytest.mark.parametrize("end", ["a failed call", "the budget"])
async def test_work_the_check_was_rewriting_comes_back(tmp_path, how, end):
    def turns(target):
        failed = end == "a failed call"
        rewriting = sh(how.format(t=target), (0, 0, 0) if failed else (90_000, 0, 0))
        last = REFUSED if failed else chat_sse(text="The memo was being rewritten.")
        return [write(target, WHOLE), chat_sse(text="first summary"), rewriting, last]

    result, model, _, target = await trial(tmp_path, turns)
    assert target.read_text() == WHOLE
    assert lines(result, f"independent: put back {target}: ")
    assert result.ended_by == "done"
    # the model that writes the summary is told; the first summary describes the file that came back
    told = "was put back as it stood before your check: memo.md (" in last_user(model.requests[-1])
    assert told == (end == "the budget") and "worse than it found them" not in result.final_message


async def test_empty_turns_in_the_middle_of_a_rewrite_are_no_answer(tmp_path):
    def turns(target):
        part = write(target, "# QX memo, rev B\n\nPart 1 of 4.\n")
        return [write(target, WHOLE), chat_sse(text=SUMMARY), part, *[chat_sse(text="") for _ in range(12)]]

    result, _, _, target = await trial(tmp_path, turns)
    assert target.read_text() == WHOLE and result.ended_by == "done"
    assert lines(result, f"independent: put back {target}: cut short")
    assert result.final_message.startswith(SUMMARY.strip()) and "Corrected after" not in result.final_message


async def in_a_folder(tmp_path, turns, task="Write all your deliverables in `{out}/`."):
    out = tmp_path / "work" / "output"
    env = {**CAP, "PLE_OFF": off()}
    result, model, _ = await run_scripted(tmp_path, turns(out), task.format(out=out), env=env, check=True)
    return result, model, out


async def test_a_file_in_a_folder_that_lost_most_of_what_it_held_is_asked_about(tmp_path):
    part = "# QX memo\n\nCorrected: the duty point is 12.9 L/s.\n"

    def turns(out):
        return [
            *(write(out / "memo.md", WHOLE), chat_sse(text=SUMMARY)),
            *(write(out / "memo.md", part), chat_sse(text=CORRECTED), chat_sse(text=CORRECTED)),
        ]

    _, model, out = await in_a_folder(tmp_path, turns)
    asked = last_user(model.requests[4])
    assert asked.startswith(f"{out}/memo.md holds {len(part)} bytes; before your check it held {len(WHOLE):,}.")
    assert "/memo.md." in asked.split("the earlier version is at ")[1]


async def test_a_file_in_a_folder_that_is_a_deliverable_too_is_named_once(tmp_path):
    def turns(out):
        removed = sh(f"rm {out}/memo.md", (90_000, 0, 0))
        written = write(out / "memo.md", WHOLE), write(out / "calc.csv", "item,kW\npump,4\n")
        return [*written, chat_sse(text="first summary"), removed, chat_sse(text="Rebuilding it.")]

    task = "Save everything in `{out}/`. Write your memo to `{out}/memo.md`."
    result, model, out = await in_a_folder(tmp_path, turns, task)
    assert "before your check: memo.md (missing). Describe" in last_user(model.requests[4])
    assert len(lines(result, "independent: put back")) == 1 and (out / "memo.md").read_text() == WHOLE


async def test_a_check_with_nothing_to_correct_may_repeat_the_summary(tmp_path):
    def turns(target):
        return [write(target, WHOLE), chat_sse(text=SUMMARY), chat_sse(text=SUMMARY)]

    result, model, _, _ = await trial(tmp_path, turns)
    assert len(model.requests) == 3 and result.final_message.startswith(SUMMARY.strip())


async def test_a_file_the_check_answers_over_while_it_is_broken_comes_back(tmp_path):
    def turns(target):
        return [
            write(target, '{"a": 1}'),
            chat_sse(text="first summary"),
            sh(f"printf '{{broken' > {target}"),
            chat_sse(text="second summary"),
            sh(f"printf '{{broken again' > {target}"),
            chat_sse(text="third summary"),
        ]

    keep = str(tmp_path / "work" / "keep")  # the sandbox reads only under its root, a task container anywhere
    result, _, _, target = await trial(tmp_path, turns, name="r.json", env={"PLE_KEEP_DIR": keep})
    assert target.read_text() == '{"a": 1}'
    assert lines(result, f"independent: put back {target}: unreadable")
    assert result.final_message.startswith("third summary\n\nThe independent check left")


@pytest.mark.parametrize("end", ["an answer", "a failed call", "the budget"])
async def test_no_copies_are_left_behind(tmp_path, end):
    keep = tmp_path / "work" / "keep"

    def turns(target):
        spent = (90_000, 0, 0) if end == "the budget" else (0, 0, 0)
        ends = REFUSED if end == "a failed call" else chat_sse(text=CORRECTED)
        seen = sh(f"find {keep} -type f > {target.parent}.seen; rm {target}; echo '# QX memo' > {target}", spent)
        return [write(target, WHOLE), chat_sse(text=SUMMARY), seen, ends, chat_sse(text=CORRECTED)]

    _, _, _, target = await trial(tmp_path, turns, env={"PLE_KEEP_DIR": str(keep)})
    assert "0-memo.md" in (target.parent.parent / "output.seen").read_text() and not list(keep.iterdir())


async def test_a_correction_stands_when_a_later_call_fails(tmp_path):
    def turns(target):
        corrected = write(target, WHOLE.replace("passes", "fails"))
        return [write(target, WHOLE), chat_sse(text="first summary"), corrected, REFUSED]

    result, _, _, target = await trial(tmp_path, turns)
    assert target.read_text() == WHOLE.replace("passes", "fails")
    assert not lines(result, "independent: put back")


SUMMARY = "Memo delivered. " + "Pump QX-1 runs at 12.4 L/s against a limit of 15 L/s (memo, section 3). " * 20
CORRECTED = SUMMARY.replace("12.4", "12.9").strip()
REMARK = "I checked the memo against the project files. No corrections were needed."


async def test_a_remark_is_sent_back_once_for_the_whole_summary(tmp_path):
    def turns(target):
        answers = [chat_sse(text=REMARK), chat_sse(text=CORRECTED)]
        return [write(target, WHOLE), chat_sse(text=SUMMARY), *answers]

    result, model, _, _ = await trial(tmp_path, turns)
    assert last_user(model.requests[3]) == independent.ASK_WHOLE
    assert result.final_message.startswith(CORRECTED) and REMARK not in result.final_message


async def test_a_second_remark_is_added_to_the_first_summary(tmp_path):
    def turns(target):
        return [write(target, WHOLE), chat_sse(text=SUMMARY), chat_sse(text="Checked."), chat_sse(text=REMARK)]

    result, model, _, _ = await trial(tmp_path, turns)
    assert len(model.requests) == 4
    assert result.final_message.startswith(f"{SUMMARY.strip()}\n\nAfter an independent check: {REMARK}\n")


async def test_a_rewrite_that_drops_most_of_a_file_is_asked_about(tmp_path):
    part = "# QX memo\n\nCorrected: the duty point is 12.9 L/s.\n"

    def turns(target):
        whole = WHOLE.replace("passes", "fails")
        return [
            *(write(target, WHOLE), chat_sse(text=SUMMARY)),
            *(write(target, part), chat_sse(text=CORRECTED)),
            *(write(target, whole), chat_sse(text=CORRECTED)),
        ]

    result, model, _, target = await trial(tmp_path, turns)
    asked = last_user(model.requests[4])
    assert asked.startswith(f"{target} holds {len(part)} bytes; before your check it held {len(WHOLE):,}.")
    assert "the earlier version is at " in asked and asked.endswith(independent.ASK_AGAIN)
    assert "fails" in target.read_text() and result.final_message.startswith(CORRECTED)


async def test_the_budget_ends_before_the_check_has_answered(tmp_path):
    def turns(target):
        looking = sh("true", (90_000, 0, 0))
        return [write(target, WHOLE), chat_sse(text=SUMMARY), looking, chat_sse(text=REMARK)]

    result, model, _, _ = await trial(tmp_path, turns)
    assert independent.CLOSING in last_user(model.requests[3])
    assert result.final_message.startswith(SUMMARY.strip()) and REMARK in result.final_message


async def test_the_check_s_own_summary_outlives_a_call_that_fails_later(tmp_path):
    def turns(target):
        corrected = write(target, WHOLE.replace("passes", "fails"))
        again = write(target, WHOLE.replace("passes", "fails by 2%"))
        broken = sh(f"mkdir -p {target.parent} && : > {target}")
        return [
            *(write(target, WHOLE), chat_sse(text=SUMMARY)),
            *(corrected, broken, chat_sse(text=CORRECTED)),  # the empty file is sent back once
            *(again, REFUSED),
        ]

    result, model, _, target = await trial(tmp_path, turns)
    assert last_user(model.requests[5]).endswith(independent.ASK_AGAIN)
    assert "fails by 2%" in target.read_text()
    named = f"{CORRECTED}\n\nCorrected after this summary was written: memo.md."
    assert result.final_message.startswith(named)


async def test_files_corrected_before_a_failed_call_are_named(tmp_path):
    def turns(target):
        corrected = write(target, WHOLE.replace("passes", "fails"))
        return [write(target, WHOLE), chat_sse(text=SUMMARY), corrected, REFUSED]

    result, _, _, _ = await trial(tmp_path, turns)
    assert result.final_message.startswith(f"{SUMMARY.strip()}\n\nCorrected after this summary was written: memo.md.")


async def test_a_put_back_file_is_told_to_the_model_that_writes_the_summary(tmp_path):
    def turns(target):
        return [
            *(write(target, WHOLE), chat_sse(text=SUMMARY)),
            *(sh(f"rm {target}", (90_000, 0, 0)), chat_sse(text=CORRECTED)),
        ]

    result, model, _, target = await trial(tmp_path, turns)
    assert "was put back as it stood before your check: memo.md (missing)." in last_user(model.requests[3])
    assert target.read_text() == WHOLE and result.final_message.startswith(CORRECTED)


class Agent:
    """An agent whose conversations are the functions in `runs`, one after the other."""

    finish_margin = 180

    def __init__(self, session, spend, *runs):
        self.session, self.spend, self.runs = session, spend, list(runs)
        self.messages, self.prompt_tokens = [{"role": "system", "content": "rules"}], 80_000

    async def run(self):
        try:
            return await self.runs.pop(0)()
        except AssertionError as exc:  # `checked` would take it for a failed call
            pytest.fail(str(exc))


@pytest.fixture
def checking(monkeypatch):
    """`checked` with the check's opening and the container stood in for: (session, stamps as the check sees them)."""
    session, stamps = Session(left=900.0), {"/app/memo.md": ("file", 10, "1")}
    conversation(monkeypatch, session)

    async def opened(session, agent, text):
        session.final_message = text
        run = orchestrator.Run(total_sec=1000.0, checking=True, summary=text, first_version=True)
        run.stamps = run.as_of = dict(stamps)
        orchestrator._runs[session] = run
        return True

    async def now(session):
        return dict(stamps)

    async def nothing(*args, **kwargs):
        return [], True

    monkeypatch.setattr(orchestrator, "_open_check", opened)
    monkeypatch.setattr(orchestrator.guard, "stamps", now)
    monkeypatch.setattr(orchestrator.guard, "put_back", nothing)
    monkeypatch.setattr(orchestrator.guard, "drop_copies", nothing)
    return session, stamps


def puts_back(monkeypatch, *answers):
    """Has the guard answer each call to compare the deliverables with their copies with the next of `answers`."""
    left, asked = list(answers), []

    async def put_back(session, kept, finished):
        asked.append(finished)
        return left.pop(0)

    monkeypatch.setattr(orchestrator.guard, "put_back", put_back)
    return asked


async def first():
    return SUMMARY


async def test_a_closing_call_cut_off_mid_sentence_is_no_summary(checking):
    session, stamps = checking

    async def second():
        assert independent.CLOSING in await orchestrator.summary_note(session)
        stamps["/app/memo.md"] = ("file", 12, "2")
        session.final_message = "The memo says that the pump"  # what the loop keeps of a reply that was cut off
        return session.final_message

    text = await orchestrator.checked(session, Agent(session, Spend(0.2, 1.0), first, second))
    assert text == f"{SUMMARY.strip()}\n\nCorrected after this summary was written: memo.md."


@pytest.mark.parametrize("stop", [taskbridge.Cancelled, asyncio.CancelledError])
async def test_a_cancel_during_the_check_keeps_the_first_summary(checking, stop):
    session, _ = checking

    async def second():
        session.final_message = "Let me look at the pump curve."
        orchestrator._runs[session].stamps = {"/app/memo.md": ("file", 12, "2")}  # as last seen before a call
        raise stop()

    with pytest.raises(stop):
        await orchestrator.checked(session, Agent(session, Spend(0.2, 1.0), first, second))
    assert session.final_message == f"{SUMMARY.strip()}\n\nCorrected after this summary was written: memo.md."


async def test_empty_turns_are_no_answer(checking):
    session, stamps = checking

    async def second():
        session.final_message = "Let me look at the pump curve."  # beside a tool call, before the empty turns
        await orchestrator.before_call(session, Spend(0.2, 1.0))
        stamps["/app/memo.md"] = ("file", 12, "2")
        assert await orchestrator.on_text(session, Spend(0.2, 1.0), said=False) == independent.ASK_WHOLE
        assert await orchestrator.on_text(session, Spend(0.2, 1.0), said=False) is None
        assert not orchestrator._runs[session].finished
        return session.final_message

    text = await orchestrator.checked(session, Agent(session, Spend(0.2, 1.0), first, second))
    assert text == f"{SUMMARY.strip()}\n\nCorrected after this summary was written: memo.md."


async def test_empty_turns_are_no_answer_when_looking_at_the_files_fails(checking, monkeypatch):
    session, _ = checking

    async def broken(*args, **kwargs):
        raise RuntimeError("the container is busy")

    async def second():
        monkeypatch.setattr(orchestrator, "_check_answer", broken)
        assert await orchestrator.on_text(session, Spend(0.2, 1.0), said=False) is None
        assert not orchestrator._runs[session].finished
        assert await orchestrator.on_text(session, Spend(0.2, 1.0), said=True) is None
        assert orchestrator._runs[session].finished
        return session.final_message

    await orchestrator.checked(session, Agent(session, Spend(0.2, 1.0), first, second))


async def test_a_cancel_after_the_put_back_names_no_file_that_went_back(checking, monkeypatch):
    session, _ = checking
    puts_back(monkeypatch, ([Put("/app/memo.md", "cut short")], True))

    async def second():
        orchestrator._runs[session].stamps = {"/app/memo.md": ("file", 3, "9")}  # the stub, as last seen
        assert "memo.md (cut short). Describe" in await orchestrator.summary_note(session)
        raise taskbridge.Cancelled()

    with pytest.raises(taskbridge.Cancelled):
        await orchestrator.checked(session, Agent(session, Spend(0.2, 1.0), first, second))
    assert session.final_message == SUMMARY.strip()


async def test_a_file_that_could_not_be_put_back_is_told(checking, monkeypatch):
    session, _ = checking
    lost, memo = Put("/app/out/r.json", "unreadable", False), Put("/app/memo.md", "missing")
    asked = puts_back(monkeypatch, ([lost, memo], False), ([lost], False))

    async def second():
        note = await orchestrator.summary_note(session)
        assert "before your check: memo.md (missing). Describe" in note
        assert "could not be put back: r.json (unreadable)." in note
        return ""

    text = await orchestrator.checked(session, Agent(session, Spend(0.2, 1.0), first, second))
    assert asked == [False, False]  # the second look was for what the first one could not do
    assert "memo.md" not in text  # the first summary describes it as it is again
    assert text.startswith(SUMMARY.strip()) and "could not be put back: r.json." in text


async def test_copies_that_are_still_needed_stay(checking, monkeypatch):
    session, _ = checking
    dropped = []

    async def drop(session, kept):
        dropped.append(kept)

    monkeypatch.setattr(orchestrator.guard, "drop_copies", drop)
    for whole in (False, True):
        puts_back(monkeypatch, ([], whole))
        await orchestrator.checked(session, Agent(session, Spend(0.2, 1.0), first, first))
        assert len(dropped) == whole


async def test_what_comes_back_on_the_second_look_is_not_called_lost(checking, monkeypatch):
    session, _ = checking
    memo, table = Put("/app/memo.md", "missing"), Put("/app/calc.csv", "empty")
    puts_back(monkeypatch, ([memo._replace(done=False), table], False), ([memo, table], True))

    async def second():
        assert "could not be put back: memo.md (missing)." in await orchestrator.summary_note(session)
        return CORRECTED

    text = await orchestrator.checked(session, Agent(session, Spend(0.2, 1.0), first, second))
    assert text.startswith(CORRECTED) and text.endswith("the versions from before it were put back: memo.md.")


async def test_files_put_back_are_compared_again_only_after_another_call(checking, monkeypatch):
    session, _ = checking
    asked = puts_back(monkeypatch, *[([], True)] * 3)

    async def second():
        await orchestrator.summary_note(session)
        return SUMMARY

    await orchestrator.checked(session, Agent(session, Spend(0.2, 1.0), first, second))
    assert asked == [False]

    async def resumed():
        await orchestrator.summary_note(session)
        await orchestrator.before_call(session, Spend(0.2, 1.0))  # the conversation went on after all
        return SUMMARY

    await orchestrator.checked(session, Agent(session, Spend(0.2, 1.0), first, resumed))
    assert asked == [False] * 3


async def test_the_final_message_names_a_few_of_many_files(checking, monkeypatch):
    session, _ = checking
    many = [Put(f"/app/out/t_{i:02}.csv", "unreadable") for i in range(40)]
    puts_back(monkeypatch, ([*many, Put("/app/out", "missing", count=60)], True))

    async def second():
        session.final_message = CORRECTED
        await orchestrator.on_text(session, Spend(0.2, 1.0))
        return CORRECTED

    text = await orchestrator.checked(session, Agent(session, Spend(0.2, 1.0), first, second))
    assert text.endswith("were put back: " + ", ".join(f"t_{i:02}.csv" for i in range(10)) + " and 90 more.")
