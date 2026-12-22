"""The sample loop with the task states on, run as a subprocess against scripted model turns.

The scripted model is priced at US$3.00 per million input tokens, so with a US$1.00 cap a turn that reports
40,000 prompt tokens spends 12% of the budget.
"""

import itertools
import json
import re

from ple import orchestrator
from ple.playbooks import LINES
from tests.sse import chat_sse
from tests.test_e2e_guard import run_scripted, write

CAP = {"TOKEN_BUDGET": "1.00"}


def bash(usage=(40_000, 0, 0)):
    return chat_sse(tool_call=("bash", {"command": "true"}), usage=usage)


def first_user(request) -> str:
    return request["messages"][1]["content"]


def last_tool(request) -> str:
    message = request["messages"][-1]
    assert message["role"] == "tool"
    return message["content"]


async def test_the_first_message_carries_the_schedule(tmp_path):
    target = tmp_path / "work" / "output" / "r.json"
    turns = [write(target, '{"a": 1}'), chat_sse(text="done")]
    _, model, _ = await run_scripted(tmp_path, turns, f"Write `{target}`.", env=CAP)
    assert "\n\nHow this task is run\nYou have US$1.00 of model spend and about 5 minutes." in first_user(
        model.requests[0]
    )
    assert first_user(model.requests[0]).endswith(f"Deliverables: {target}")


async def test_the_first_message_carries_the_cards_that_fit(tmp_path):
    for folder, off in (("on", ""), ("off", "skills")):
        (tmp_path / folder).mkdir()
        target = tmp_path / folder / "work" / "output" / "sizing.json"
        task = f"Size the feeder conductors for panel LP-2 and check voltage drop on each branch circuit; write `{target}`."
        turns = [write(target, '{"a": 1}'), chat_sse(text="done")]
        _, model, _ = await run_scripted(tmp_path / folder, turns, task, env={**CAP, "PLE_OFF": off})
        first = first_user(model.requests[0])
        assert ("\n\nMethods that fit this task:\n\n# Cable and feeder sizing\n1. " in first) == (not off)


async def test_states_off_leaves_the_first_message_alone(tmp_path):
    target = tmp_path / "work" / "output" / "r.json"
    turns = [bash(), write(target, '{"a": 1}'), chat_sse(text="done")]
    result, model, _ = await run_scripted(tmp_path, turns, f"Write `{target}`.", env={**CAP, "PLE_OFF": "states"})
    assert "How this task is run" not in first_user(model.requests[0])
    assert "of the budget used" not in last_tool(model.requests[1])
    assert not [line for line in result.logs if line.startswith("ple: state")]


async def test_briefs_arrive_at_their_shares(tmp_path):
    target = tmp_path / "work" / "output" / "r.json"
    turns = [bash(), bash(), bash(), write(target, '{"a": 1}'), chat_sse(text="done")]
    result, model, _ = await run_scripted(tmp_path, turns, f"Write `{target}`.", env=CAP)
    assert "\n\nStage 2, basis (12% of the budget used). Stop reading for now." in last_tool(model.requests[1])
    assert (
        f"\n\nStage 3, first version (24% of the budget used). Write a complete first version of every deliverable now: {target}."
        in last_tool(model.requests[2])
    )
    assert last_tool(model.requests[3]).endswith(
        f"\n\n36% of the budget is used and these deliverables do not exist yet: {target}."
        " Write them now, complete, with what you have. Nothing else matters until they exist."
    )
    for line in ("ple: state: basis at 12% (budget)", "ple: state: compute at 24% (budget)"):
        assert line in result.logs
    assert "ple: first-version-late: 36%, missing 1" in result.logs
    assert result.ended_by == "done"


async def test_a_jump_over_two_states_sends_one_brief(tmp_path):
    target = tmp_path / "work" / "output" / "r.json"
    turns = [bash((80_000, 0, 0)), write(target, '{"a": 1}'), chat_sse(text="done")]
    result, model, _ = await run_scripted(tmp_path, turns, f"Write `{target}`.", env=CAP)
    assert "Stage 3, first version (24% of the budget used)." in last_tool(model.requests[1])
    assert "Stage 2, basis" not in last_tool(model.requests[1])
    assert not [line for line in result.logs if line.startswith("ple: state: basis")]


async def test_first_version_is_noted_when_the_file_appears(tmp_path):
    target = tmp_path / "work" / "output" / "r.json"
    turns = [chat_sse(tool_call=("write_file", {"path": str(target), "content": '{"a": 1}'}), usage=(40_000, 0, 0))]
    turns += [bash(), bash(), chat_sse(text="done")]
    result, model, _ = await run_scripted(tmp_path, turns, f"Write `{target}`.", env=CAP)
    assert "ple: first-version: at 12%" in result.logs
    assert "Stage 4, improve (24% of the budget used)." in last_tool(model.requests[2])
    assert not [r for r in model.requests if "do not exist yet" in str(r["messages"][-1]["content"])]


async def test_first_version_reminders_stop_after_four(tmp_path):
    target = tmp_path / "work" / "output" / "r.json"
    turns = [bash((84_000, 0, 0))] + [bash((17_000, 0, 0)) for _ in range(9)]
    turns += [write(target, '{"a": 1}'), chat_sse(text="done")]
    result, model, _ = await run_scripted(tmp_path, turns, f"Write `{target}`.", env=CAP)
    reminded = [r for r in model.requests if "do not exist yet" in str(r["messages"][-1]["content"])]
    assert len(reminded) == 4
    assert len([line for line in result.logs if line.startswith("ple: first-version-late")]) == 4
    assert result.ended_by == "done"


async def test_a_task_that_ignores_the_reminders_still_reaches_issue(tmp_path):
    target = tmp_path / "work" / "output" / "r.json"
    turns = [bash((84_000, 0, 0))] + [bash((17_000, 0, 0)) for _ in range(12)]
    turns += [write(target, '{"a": 1}'), chat_sse(text="done")]
    result, model, _ = await run_scripted(tmp_path, turns, f"Write `{target}`.", env=CAP)
    assert len([line for line in result.logs if line.startswith("ple: first-version-late")]) == 4
    assert "ple: state: issue at 86% (budget)" in result.logs
    assert "ple: issue: 86%, missing 1" in result.logs
    assert str(target) in last_tool(model.requests[13])
    assert target.read_text() == '{"a": 1}'


async def test_tool_results_show_the_budget_used(tmp_path):
    target = tmp_path / "work" / "output" / "r.json"
    turns = [bash(), write(target, '{"a": 1}'), chat_sse(text="done")]
    _, model, _ = await run_scripted(tmp_path, turns, f"Write `{target}`.", env=CAP)
    assert "\n[12% of the budget used]" in last_tool(model.requests[1])


def last_user(request) -> str:
    return [m for m in request["messages"] if m["role"] == "user"][-1]["content"]


async def test_an_early_answer_without_files_is_sent_back(tmp_path):
    target = tmp_path / "work" / "output" / "r.json"
    turns = [chat_sse(text="done"), write(target, '{"a": 1}'), chat_sse(text="done")]
    result, model, _ = await run_scripted(tmp_path, turns, f"Write `{target}`.", env=CAP)
    assert last_user(model.requests[1]) == (
        f"You answered without calling a tool, but these deliverables do not exist yet: {target}."
        " Write them now, then answer again."
    )
    assert result.final_message.startswith("done")
    assert "ple: return: compute, nothing delivered" in result.logs
    assert target.read_text() == '{"a": 1}'


async def test_a_model_that_keeps_answering_early_is_sent_back_until_it_writes(tmp_path):
    target = tmp_path / "work" / "output" / "r.json"
    turns = [chat_sse(text="done")] * 5 + [write(target, '{"a": 1}'), chat_sse(text="done")]
    result, _, _ = await run_scripted(tmp_path, turns, f"Write `{target}`.", env=CAP)
    assert result.logs.count("ple: return: compute, nothing delivered") == 5
    assert target.read_text() == '{"a": 1}'


async def test_with_sendback_off_a_fourth_early_answer_is_not_sent_back(tmp_path):
    target = tmp_path / "work" / "output" / "r.json"
    turns = [chat_sse(text="done")] * 5 + [write(target, '{"a": 1}'), chat_sse(text="done")]
    env = {**CAP, "PLE_OFF": "sendback,stubs"}
    result, _, _ = await run_scripted(tmp_path, turns, f"Write `{target}`.", env=env)
    assert result.logs.count("ple: return: compute, nothing delivered") == 3
    assert not target.exists()


async def test_qa_sends_back_problems_that_changed_and_once_fixed_it_finishes(tmp_path):
    target = tmp_path / "work" / "out" / "pumps.csv"
    instruction = f"Write `{target}` with columns `pump_id` and `flow_gpm`."
    wrong, worse, right = "pump_id,flow\nP-1,120\n", "pump,flow\nP-1,120\n", "pump_id,flow_gpm\nP-1,120\n"
    turns = [write(target, wrong), chat_sse(text="done"), write(target, worse), chat_sse(text="fixed")]
    turns += [write(target, right), chat_sse(text="final")]
    result, model, _ = await run_scripted(tmp_path, turns, instruction, env=CAP)
    assert f"{target}: has no column `flow_gpm`" in last_user(model.requests[2])
    assert last_user(model.requests[4]).startswith("These problems remain in the issued files. Fix only these")
    assert f"{target}: has no column `pump_id`" in last_user(model.requests[4])
    assert len(model.requests) == 6
    assert result.final_message.startswith("final")
    assert "ple: return: compute, QA" in result.logs


async def test_qa_sends_remaining_problems_back_once_fixed_it_finishes(tmp_path):
    target = tmp_path / "work" / "out" / "pumps.csv"
    instruction = f"Write `{target}` with columns `pump_id` and `flow_gpm`."
    wrong, right = "pump_id,flow\nP-1,120\n", "pump_id,flow_gpm\nP-1,120\n"
    turns = [write(target, wrong), chat_sse(text="done"), write(target, wrong + "P-2,90\n"), chat_sse(text="fixed")]
    turns += [write(target, right), chat_sse(text="final")]
    result, model, _ = await run_scripted(tmp_path, turns, instruction, env=CAP)
    assert f"{target}: has no column `flow_gpm`" in last_user(model.requests[2])
    assert last_user(model.requests[4]).startswith("These problems remain in the issued files. Fix only these")
    assert f"{target}: has no column `flow_gpm`" in last_user(model.requests[4])
    assert len(model.requests) == 6
    assert result.final_message.startswith("final")
    assert "ple: return: compute, QA" in result.logs


async def test_check_brief_arrives_at_seventy_percent(tmp_path):
    target = tmp_path / "work" / "output" / "r.json"
    first = chat_sse(tool_call=("write_file", {"path": str(target), "content": '{"a": 1}'}), usage=(240_000, 0, 0))
    result, model, _ = await run_scripted(tmp_path, [first, chat_sse(text="done")], f"Write `{target}`.", env=CAP)
    assert last_tool(model.requests[1]).endswith(
        "\n\nStage 5, check (72% of the budget used). Stop adding scope. Open each deliverable and check it against"
        " the task's requirements; fix only what is wrong."
        f" {LINES['calc']['check']}"
    )
    assert "ple: state: check at 72% (budget)" in result.logs
    assert result.final_message.startswith("done")


async def test_issue_brief_names_what_is_missing(tmp_path):
    target = tmp_path / "work" / "output" / "r.json"
    turns = [bash((290_000, 0, 0)), write(target, '{"a": 1}'), chat_sse(text="summary")]
    result, model, _ = await run_scripted(tmp_path, turns, f"Write `{target}`.", env=CAP)
    brief = last_tool(model.requests[1])
    assert "Stage 6, issue (87% of the budget used)." in brief
    assert f"Still missing: {target}. Write the best version you have now." in brief
    assert target.read_text() == '{"a": 1}'
    assert result.final_message.startswith("summary")
    assert "ple: issue: 87%, missing 1" in result.logs


async def test_the_task_stops_at_ninety_five_percent(tmp_path):
    target = tmp_path / "work" / "output" / "r.json"
    turns = [bash((320_000, 0, 0)), chat_sse(text="summary")]
    result, model, _ = await run_scripted(tmp_path, turns, f"Write `{target}`.", env=CAP)
    assert len(model.requests) == 2
    assert "Stop working now and answer with your final summary" in last_user(model.requests[1])
    assert "ple: stop: 96%" in result.logs
    assert "ple: spend cap reached: $0.96 of $1.00" in result.logs


async def test_ninety_two_percent_is_not_the_stop_with_states_on(tmp_path):
    target = tmp_path / "work" / "output" / "r.json"
    turns = [bash((307_000, 0, 0)), write(target, '{"a": 1}'), chat_sse(text="summary")]
    result, _, _ = await run_scripted(tmp_path, turns, f"Write `{target}`.", env=CAP)
    assert target.read_text() == '{"a": 1}'
    assert not [line for line in result.logs if line.startswith("ple: spend cap reached")]


def project(tmp_path):
    root = tmp_path / "work"
    (root / "specs").mkdir(parents=True)
    (root / "specs" / "Pump_Spec_RevB.txt").write_text("flow 120 gpm")
    return root


async def test_the_first_message_describes_the_container(tmp_path):
    root = project(tmp_path)
    instruction = f"Write `{root}/output/pumps.csv`."
    result, model, _ = await run_scripted(tmp_path, [chat_sse(text="done")], instruction, env={"PLE_OFF": "nudge"})
    first = first_user(model.requests[0])
    assert first.startswith(instruction)
    assert "\n\nThe container\nOS: " in first and ". Python 3." in first
    assert "\nFiles (1):\n- specs/Pump_Spec_RevB.txt (12 B)" in first
    assert first.index("The container") < first.index("How this task is run")
    assert [line for line in result.logs if line.startswith("ple: probe: 1 files, ")]


async def test_probe_off_leaves_it_out(tmp_path):
    root = project(tmp_path)
    instruction = f"Write `{root}/output/pumps.csv`."
    _, model, _ = await run_scripted(tmp_path, [chat_sse(text="done")], instruction, env={"PLE_OFF": "nudge,probe"})
    assert "The container" not in first_user(model.requests[0])


async def test_each_new_switch_alone_changes_only_its_part(tmp_path):
    (tmp_path / "a").mkdir()
    target = tmp_path / "a" / "work" / "output" / "r.json"
    turns = [chat_sse(text="done"), bash(), write(target, '{"a": 1}'), chat_sse(text="done")]
    result, model, _ = await run_scripted(tmp_path / "a", turns, f"Write `{target}`.", env={**CAP, "PLE_OFF": "states"})
    assert "How this task is run" not in first_user(model.requests[0])
    assert "The container" in first_user(model.requests[0])
    assert last_user(model.requests[1]).startswith("Before you finish, these deliverables need attention:")
    assert "of the budget used" not in last_tool(model.requests[2])
    assert [line for line in result.logs if line.startswith("ple: tools: ")]

    (tmp_path / "b").mkdir()
    target = tmp_path / "b" / "work" / "output" / "r.json"
    turns = [bash(), write(target, '{"a": 1}'), chat_sse(text="done")]
    result, model, _ = await run_scripted(tmp_path / "b", turns, f"Write `{target}`.", env={**CAP, "PLE_OFF": "trace"})
    assert "How this task is run" in first_user(model.requests[0])
    assert "Stage 2, basis (12% of the budget used)." in last_tool(model.requests[1])
    assert not [line for line in result.logs if line.startswith("ple:")]
    assert result.final_message.startswith("done")


async def test_with_cache_off_the_stop_stays_at_ninety_percent(tmp_path):
    """Without the cache the summary call re-prices the whole conversation, so it keeps the sample's margin."""
    target = tmp_path / "work" / "output" / "r.json"
    turns = [bash((307_000, 0, 0)), chat_sse(text="summary")]
    result, model, _ = await run_scripted(tmp_path, turns, f"Write `{target}`.", env={**CAP, "PLE_OFF": "cache"})
    assert len(model.requests) == 2
    assert "ple: spend cap reached: $0.92 of $1.00" in result.logs
    assert "ple: stop: 92%" in result.logs


def well_formed(messages) -> list[str]:
    """What an endpoint would refuse: a tool result without its call, a call left unanswered, two user turns in a row."""
    problems, waiting = [], []
    for n, m in enumerate(messages):
        if m["role"] == "tool":
            if m["tool_call_id"] not in waiting:
                problems.append(f"{n}: a tool result without its call")
            else:
                waiting.remove(m["tool_call_id"])
            continue
        if waiting:
            problems.append(f"{n}: a call left unanswered")
        waiting = [c["id"] for c in m.get("tool_calls") or []] if m["role"] == "assistant" else []
        if m["role"] == "user" and n and messages[n - 1]["role"] == "user":
            problems.append(f"{n}: a user message after a user message")
    return problems


async def through_every_state(tmp_path, env):
    """A scripted trial that meets briefs, a reminder, both returns, the check note, the stop and a refused call
    at the summary."""
    target = tmp_path / "work" / "out" / "pumps.csv"
    wrong, right, k = "pump_id,flow\nP-1,120\n", "pump_id,flow_gpm\nP-1,120\n", 1000
    worse = "pump,flow\nP-1,120\n"

    def put(content, usage):
        return chat_sse(tool_call=("write_file", {"path": str(target), "content": content}), usage=usage)

    turns = [
        bash((40 * k, 0, 0)),  # 12%: the basis brief
        bash((40 * k, 0, 0)),  # 24%: the compute brief
        bash((40 * k, 0, 0)),  # 36%: a reminder
        chat_sse(text="done", usage=(10 * k, 0, 0)),  # nothing delivered: sent back
        put(wrong, (10 * k, 0, 0)),
        chat_sse(text="done", usage=(10 * k, 0, 0)),  # the check note
        put(worse, (10 * k, 0, 0)),
        chat_sse(text="fixed", usage=(10 * k, 0, 0)),  # other problems now: sent back from QA
        bash((65 * k, 0, 0)),  # 70%: the check brief
        bash((50 * k, 0, 0)),  # 85%: the issue brief
        bash((35 * k, 0, 0)),  # 96%: the stop
        put(right, (k, 0, 0)),  # a tool call in answer to the summary request: refused
        chat_sse(text="summary", usage=(k, 0, 0)),
    ]
    instruction = f"Write `{target}` with columns `pump_id` and `flow_gpm`."
    return await run_scripted(tmp_path, turns, instruction, env=env)


async def test_every_request_extends_the_one_before_through_all_the_states(tmp_path):
    """Nothing already sent is changed, so the provider's prompt cache keeps matching. A stage's compaction
    replaces the conversation on purpose, so it is off here."""
    target = tmp_path / "work" / "out" / "pumps.csv"
    worse = "pump,flow\nP-1,120\n"
    result, model, _ = await through_every_state(tmp_path, {**CAP, "PLE_OFF": "stagecompact"})
    sent = model.requests
    assert len(sent) == 13
    for earlier, later in itertools.pairwise(sent):
        assert later["messages"][: len(earlier["messages"])] == earlier["messages"]
        assert later["tools"] == earlier["tools"]
    assert {r["tool_choice"] for r in sent} == {"auto"}
    assert well_formed(sent[-1]["messages"]) == []
    for kind in ("state", "first-version", "first-version-late", "return", "check-note", "issue", "stop", "summary"):
        assert [line for line in result.logs if line.startswith(f"ple: {kind}:")], kind
    assert result.final_message.startswith("summary")
    assert target.read_text() == worse


def write_at(path, content, usage=(40_000, 0, 0)):
    return chat_sse(tool_call=("write_file", {"path": str(path), "content": content}), usage=usage)


def standstill_notes(model) -> list[int]:
    """The requests whose newest message tells the model the deliverables have stood still."""
    return [
        n
        for n, r in enumerate(model.requests)
        if "of the budget is used and the deliverables have not changed" in str(r["messages"][-1]["content"])
    ]


async def test_a_model_that_only_reads_after_its_first_version_is_told_so(tmp_path):
    target = tmp_path / "work" / "output" / "r.json"
    turns = [write_at(target, '{"a": 1}'), *[bash() for _ in range(5)], chat_sse(text="done")]
    result, model, _ = await run_scripted(tmp_path, turns, f"Write `{target}`.", env=CAP)
    assert "ple: version: at 12%" in result.logs
    # the work is taken up at 24%, so the first note comes at the first call 15% after that
    assert "ple: standstill: 48%, unchanged since 12%" in result.logs
    assert last_tool(model.requests[4]).endswith(
        "\n\n48% of the budget is used and the deliverables have not changed since 12%. The files are graded as"
        " they stand when the budget ends. Put your results so far into the deliverables now: re-run your build"
        " script or edit the files in place. Then carry on, and update them again as results come in."
    )
    assert standstill_notes(model)[:2] == [4, 5]


async def test_a_rewrite_at_mid_budget_puts_the_next_note_off(tmp_path):
    target = tmp_path / "work" / "output" / "r.json"
    turns = [write_at(target, '{"a": 1}'), bash(), bash(), bash(), write_at(target, '{"a": 1, "b": 2}'), bash()]
    turns += [chat_sse(text="done")]
    result, model, _ = await run_scripted(tmp_path, turns, f"Write `{target}`.", env=CAP)
    assert [line for line in result.logs if line.startswith("ple: version: ")] == [
        "ple: version: at 12%",
        "ple: version: at 60%",
    ]
    assert standstill_notes(model) == [4]
    assert "Stage 5, check (72% of the budget used)." in last_tool(model.requests[6])
    assert "have not changed since" not in last_tool(model.requests[6])
    assert target.read_text() == '{"a": 1, "b": 2}'


async def test_standstill_off_sends_no_note_and_still_logs_each_version(tmp_path):
    target = tmp_path / "work" / "output" / "r.json"
    turns = [
        write_at(target, '{"a": 1}'),
        *[bash() for _ in range(4)],
        write_at(target, '{"a": 1, "b": 2}'),
        chat_sse(text="done"),
    ]
    env = {**CAP, "PLE_OFF": "standstill"}
    result, model, _ = await run_scripted(tmp_path, turns, f"Write `{target}`.", env=env)
    assert not standstill_notes(model)
    assert not [line for line in result.logs if line.startswith("ple: standstill")]
    assert [line for line in result.logs if line.startswith("ple: version")] == [
        "ple: version: at 12%",
        "ple: version: at 72%",
    ]
    assert "Keep the deliverables current" not in first_user(model.requests[0])
    assert last_tool(model.requests[2]).endswith(
        "Stage 4, improve (24% of the budget used). A first version of every deliverable exists."
        " Improve the deliverables in place; do not start over."
        f" {LINES['calc']['compute']}"
    )


def sent(requests, root, *, less_standstill=False) -> list:
    """Every message and tool list sent, with the trial's folder named ROOT; `less_standstill` takes out the
    texts the standstill switch adds to the schedule and the briefs."""
    fixed = (orchestrator.KEEP_CURRENT, orchestrator.BUILD_HINT, orchestrator.LIVE_HINT)
    dated = (orchestrator.CHECK_STANDSTILL, orchestrator.ISSUE_STANDSTILL)
    patterns = [re.escape(t) for t in fixed] + [re.escape(t).replace(re.escape("{since}"), r"\d+") for t in dated]

    def strip(content):
        return re.sub("|".join(patterns), "", content) if less_standstill and isinstance(content, str) else content

    out = [([{**m, "content": strip(m.get("content"))} for m in r["messages"]], r.get("tools")) for r in requests]
    return json.loads(json.dumps(out).replace(str(root), "ROOT"))


async def test_standstill_off_changes_nothing_else_through_all_the_states(tmp_path):
    (tmp_path / "on").mkdir()
    (tmp_path / "off").mkdir()
    on, with_it, _ = await through_every_state(tmp_path / "on", CAP)
    off, without, _ = await through_every_state(tmp_path / "off", {**CAP, "PLE_OFF": "standstill"})
    plain = sent(without.requests, tmp_path / "off")
    assert sent(without.requests, tmp_path / "off", less_standstill=True) == plain  # nothing of it was sent
    assert sent(with_it.requests, tmp_path / "on") != plain
    assert sent(with_it.requests, tmp_path / "on", less_standstill=True) == plain

    def lines(result, root):
        return [x.replace(str(root), "ROOT") for x in result.logs if x.startswith("ple: ")]

    assert lines(on, tmp_path / "on") == lines(off, tmp_path / "off")
    assert [x for x in off.logs if x.startswith("ple: version")]


async def test_a_rewrite_in_the_last_round_before_the_stop_is_logged(tmp_path):
    target = tmp_path / "work" / "output" / "r.json"
    turns = [
        write_at(target, '{"a": 1}'),  # 12%
        bash((250_000, 0, 0)),  # 87%: the issue brief, which asks for the results the model holds
        write_at(target, '{"a": 1, "b": 2}', (30_000, 0, 0)),  # 96%: the stop comes before another call
        chat_sse(text="summary", usage=(1_000, 0, 0)),
    ]
    result, model, _ = await run_scripted(tmp_path, turns, f"Write `{target}`.", env=CAP)
    assert "The files at the paths have not changed since 12%." in last_tool(model.requests[2])
    assert target.read_text() == '{"a": 1, "b": 2}'
    assert [line for line in result.logs if line.startswith("ple: version: ")] == [
        "ple: version: at 12%",
        "ple: version: at 96%",
    ]
    assert result.final_message.startswith("summary")


# --- the closing summary of a trial that did not write a deliverable ---

NOT_WRITTEN = "These deliverables were not written: {paths}. Say so plainly and give the results you have;"


def spent():
    """A turn that reads something and uses up the whole cap."""
    return chat_sse(tool_call=("bash", {"command": "true"}), usage=(400_000, 0, 0))


async def test_the_summary_is_told_which_deliverables_were_never_written(tmp_path):
    target, other = tmp_path / "work" / "output" / "r.json", tmp_path / "work" / "output" / "notes.md"
    turns = [write(other, "pump notes"), spent(), chat_sse(text="summary")]
    result, model, _ = await run_scripted(tmp_path, turns, f"Write `{target}` and `{other}`.", env=CAP)
    asked = model.requests[-1]["messages"][-1]["content"]
    assert asked.startswith("This task's spending limit is almost reached. Stop working now")
    assert NOT_WRITTEN.format(paths=target) in asked  # only the one that is missing
    assert "do not describe a file that is not there" in asked
    assert asked.endswith("Tools are closed: answer in text.")
    assert "ple: summary-missing: 1" in result.logs


async def test_a_trial_that_wrote_its_deliverables_gets_the_plain_request(tmp_path):
    target = tmp_path / "work" / "output" / "r.json"
    turns = [write(target, '{"a": 1}'), spent(), chat_sse(text="summary")]
    result, model, _ = await run_scripted(tmp_path, turns, f"Write `{target}`.", env=CAP)
    asked = model.requests[-1]["messages"][-1]["content"]
    assert asked.endswith("the key results. Tools are closed: answer in text.")
    assert "were not written" not in asked
    assert not [line for line in result.logs if line.startswith("ple: summary-missing")]


async def test_a_deliverable_written_in_the_last_round_is_not_called_missing(tmp_path):
    target = tmp_path / "work" / "output" / "r.json"
    last = chat_sse(tool_call=("write_file", {"path": str(target), "content": '{"a": 1}'}), usage=(400_000, 0, 0))
    turns = [bash(), last, chat_sse(text="summary")]
    _, model, _ = await run_scripted(tmp_path, turns, f"Write `{target}`.", env=CAP)
    assert "were not written" not in model.requests[-1]["messages"][-1]["content"]


async def test_states_off_leaves_the_summary_request_alone(tmp_path):
    target = tmp_path / "work" / "output" / "r.json"
    turns = [spent(), chat_sse(text="summary")]
    _, model, _ = await run_scripted(tmp_path, turns, f"Write `{target}`.", env={**CAP, "PLE_OFF": "states"})
    assert "were not written" not in model.requests[-1]["messages"][-1]["content"]


def effort_profile(tmp_path):
    path = tmp_path / "profiles.json"
    levels = {"low": "ok", "medium": "ok", "high": "ok", "max": "unknown: 500"}
    path.write_text(
        json.dumps({"gemini-4-neon": {"effort_levels": levels, "token_limit_param": "max_completion_tokens"}})
    )
    return {**CAP, "PLE_PROFILES": str(path)}


async def test_each_state_sends_its_effort(tmp_path):
    target = tmp_path / "work" / "output" / "r.json"
    turns = [bash((290_000, 0, 0)), write(target, '{"a": 1}'), chat_sse(text="summary")]
    _, model, _ = await run_scripted(tmp_path, turns, f"Write `{target}`.", env=effort_profile(tmp_path))
    assert [r.get("reasoning_effort") for r in model.requests[:2]] == ["medium", "low"]


async def test_the_closing_summary_keeps_the_default_effort(tmp_path):
    target = tmp_path / "work" / "output" / "r.json"
    turns = [bash((320_000, 0, 0)), chat_sse(text="summary")]
    _, model, _ = await run_scripted(tmp_path, turns, f"Write `{target}`.", env=effort_profile(tmp_path))
    assert "Stop working now" in last_user(model.requests[1])
    assert [r.get("reasoning_effort") for r in model.requests] == ["medium", "high"]


async def test_effort_off_keeps_the_default(tmp_path):
    target = tmp_path / "work" / "output" / "r.json"
    turns = [bash((290_000, 0, 0)), write(target, '{"a": 1}'), chat_sse(text="summary")]
    env = {**effort_profile(tmp_path), "PLE_OFF": "effort"}
    _, model, _ = await run_scripted(tmp_path, turns, f"Write `{target}`.", env=env)
    assert {r.get("reasoning_effort") for r in model.requests} == {"high"}


async def prompts_and_efforts(tmp_path, off):
    tmp_path.mkdir(exist_ok=True)
    target = tmp_path / "work" / "output" / "sizes.csv"
    task = f"Size each feeder cable for voltage drop and ampacity, choosing the smallest conductor. Write `{target}`."
    turns = [bash((240_000, 0, 0)), write(target, "feeder,size\nF1,4\n"), chat_sse(text="summary")]
    env = {**effort_profile(tmp_path), "PLE_OFF": off}
    _, model, _ = await run_scripted(tmp_path, turns, task, env=env)
    texts = [str(m.get("content")) for r in model.requests for m in r["messages"] if m["role"] != "assistant"]
    return "\n".join(texts), [r.get("reasoning_effort") for r in model.requests]


async def test_switches_off_leave_the_prompts_unchanged(tmp_path):
    from ple.playbooks import LINES

    lines = [text for playbook in LINES.values() for text in playbook.values()]
    on, on_effort = await prompts_and_efforts(tmp_path / "on", "")
    assert "Methods that fit this task" in on and any(line in on for line in lines) and "objective(" in on
    assert set(on_effort) != {"high"}
    off, off_effort = await prompts_and_efforts(tmp_path / "off", "skills,playbook,effort,plateau")
    assert "Methods that fit this task" not in off and not any(line in off for line in lines)
    assert "objective(" not in off and set(off_effort) == {"high"}
    assert len(off) < len(on)


REFUSED = (400, b'{"error": {"message": "the request was refused"}}')


async def test_a_failed_call_rolls_back_to_the_last_state(tmp_path):
    target = tmp_path / "work" / "output" / "r.csv"
    turns = [
        chat_sse(tool_call=("bash", {"command": "echo ready"})),
        REFUSED,
        chat_sse(tool_call=("write_file", {"path": str(target), "content": "a\n1\n"})),
        chat_sse(text="done"),
    ]
    result, model, _ = await run_scripted(tmp_path, turns, f"Write `{target}`.")
    assert target.read_text() == "a\n1\n" and result.final_message.startswith("done")
    first, again = model.requests[0]["messages"], model.requests[2]["messages"]
    assert again[: len(first)] == first
    note = again[-1]["content"]
    assert note.startswith("A model call failed (BadRequestError") and "went back" in note


async def test_the_rollback_note_names_the_files_and_the_app_actions_done(tmp_path):
    from tests.test_e2e_guard import PostingApp

    target = tmp_path / "work" / "output" / "r.csv"
    task = f"Write `{target}`. Then post the answer in the #site-ops channel."
    with PostingApp() as app:
        turns = [
            chat_sse(tool_call=("write_file", {"path": str(target), "content": "a\n1\n"})),
            chat_sse(tool_call=("apps__post_message", {"text": "42"})),
            REFUSED,
            chat_sse(text="done"),
        ]
        _, model, _ = await run_scripted(tmp_path, turns, task, mcp_servers=[app.descriptor()])
    note = model.requests[3]["messages"][-1]["content"]
    assert f"Deliverables on disk now: {target}." in note
    assert "App actions already done, not to be done again: post the answer in the #site-ops channel." in note
    names = [t["function"]["name"] for t in model.requests[3]["tools"]]
    assert names == [t["function"]["name"] for t in model.requests[0]["tools"]] and "apps__post_message" in names


async def test_rollback_off_ends_the_trial_on_a_failed_call(tmp_path):
    target = tmp_path / "work" / "output" / "r.csv"
    turns = [chat_sse(tool_call=("bash", {"command": "echo ready"})), REFUSED, chat_sse(text="done")]
    result, model, _ = await run_scripted(tmp_path, turns, f"Write `{target}`.", env={"PLE_OFF": "rollback,stubs"})
    assert len(model.requests) == 2 and not target.exists()
    assert "refused" in result.final_message or "Error" in result.final_message


def look(command, usage=(1_000, 0, 0)):
    return chat_sse(tool_call=("bash", {"command": command}), usage=usage)


async def step_efforts(tmp_path, off=""):
    target = tmp_path / "work" / "output" / "r.json"
    turns = [
        look("ls -la", (100_000, 0, 0)),
        look("cat notes.txt | head -n 20"),
        write(target, '{"a": 1}'),
        look("python3 size.py > out.txt"),
        chat_sse(text="summary"),
    ]
    env = {**effort_profile(tmp_path), "PLE_OFF": off} if off else effort_profile(tmp_path)
    _, model, _ = await run_scripted(tmp_path, turns, f"Write `{target}`.", env=env)
    return [r.get("reasoning_effort") for r in model.requests]


async def test_a_call_after_routine_reads_asks_for_medium_effort(tmp_path):
    # intake; compute after one read; two reads in a row; after a write; after a script that writes
    assert (await step_efforts(tmp_path))[:5] == ["medium", "high", "medium", "high", "high"]


async def test_stepeffort_off(tmp_path):
    assert (await step_efforts(tmp_path, off="stepeffort"))[:5] == ["medium", "high", "high", "high", "high"]


async def staged(tmp_path, off=""):
    target = tmp_path / "work" / "output" / "r.json"
    record = {"id": "R1", "text": "QX feeder drop", "limit": "<= 3 %", "source": "criteria.pdf p4"}
    turns = [chat_sse(tool_call=("requirement", record), usage=(40_000, 0, 0))]
    turns += [bash() for _ in range(8)] + [chat_sse(text="QX notes")]
    turns += [bash(), write(target, '{"a": 1}'), chat_sse(text="done")]
    env = {"TOKEN_BUDGET": "4.00", "PLE_OFF": ",".join(filter(None, [off, "draftfirst"]))}  # compacts before a draft
    return await run_scripted(tmp_path, turns, f"Write `{target}`.", env=env)


def notes_in(model):
    return {
        str(m["content"]) for r in model.requests for m in r["messages"] if str(m["content"]).startswith("Your notes")
    }


async def test_entering_a_stage_compacts_the_conversation_once(tmp_path):
    result, model, _ = await staged(tmp_path)
    (notes,) = notes_in(model)
    assert "\nQX notes\n\nRecords the harness keeps (they survive this compaction):\n- R1 hard QX feeder drop" in notes
    assert "ple: compute at" in "\n".join(result.logs) or any(
        line.startswith("ple: state: compute") for line in result.logs
    )
    assert any(line.startswith("ple: stagecompact: compute") for line in result.logs)
    assert result.ended_by == "done"


async def test_stagecompact_off(tmp_path):
    _, model, _ = await staged(tmp_path, off="stagecompact")
    assert notes_in(model) == set()


async def test_a_stage_compaction_keeps_the_records_with_the_digest_off(tmp_path):
    _, model, _ = await staged(tmp_path, off="digest")
    (notes,) = notes_in(model)
    assert "Records the harness keeps (they survive this compaction):\n- R1 hard QX feeder drop" in notes


async def test_a_stage_compaction_puts_back_the_brief_it_cut(tmp_path):
    target = tmp_path / "work" / "output" / "r.json"
    turns = [bash((10_000, 0, 0)) for _ in range(10)] + [bash()]  # compute begins at the 8th call
    turns += [chat_sse(text="QX notes"), write(target, '{"a": 1}'), chat_sse(text="done")]
    env = {**CAP, "PLE_OFF": "draftfirst"}  # the stage compaction comes before the draft
    result, model, _ = await run_scripted(tmp_path, turns, f"Write `{target}`.", env=env)
    assert any(line.startswith("ple: stagecompact: compute") for line in result.logs)
    after = next(r for r in model.requests if any(str(m["content"]).startswith("Your notes") for m in r["messages"]))
    assert "Stage 3, first version (" in str(after["messages"])
    assert result.ended_by == "done"


async def test_a_compaction_on_entering_a_stage_is_not_followed_by_a_stage_compaction(tmp_path):
    target = tmp_path / "work" / "output" / "r.json"
    turns = [bash((10_000, 0, 0)) for _ in range(7)] + [bash()]  # the 8th call enters compute over the threshold
    turns += [chat_sse(text="QX notes"), bash((32_000, 0, 0)), write(target, '{"a": 1}'), chat_sse(text="done")]
    env = {**CAP, "COMPACT_AT_TOKENS": "35000", "PLE_OFF": "draftfirst"}  # both compactions come before the draft
    result, model, _ = await run_scripted(tmp_path, turns, f"Write `{target}`.", env=env)
    assert len(notes_in(model)) == 1
    assert not any(line.startswith("ple: stagecompact") for line in result.logs)
    assert result.ended_by == "done"


async def test_stop_after_basis_ends_a_trial_whose_text_answer_moves_it_on(tmp_path):
    target = tmp_path / "work" / "output" / "r.json"
    record = {"id": "R1", "text": "QX feeder drop", "limit": "<= 3 %", "source": "criteria.pdf p4"}
    turns = [
        chat_sse(tool_call=("requirement", record), usage=(40_000, 0, 0)),
        chat_sse(text="QX basis done"),
        chat_sse(text="QX more"),
    ]
    env = {**CAP, "PLE_STOP_AFTER": "basis"}
    result, model, _ = await run_scripted(tmp_path, turns, f"Write `{target}`.", env=env)
    assert len(model.requests) == 2  # nothing delivered would send it to compute; the run ends instead
    assert "ple: stop: after basis" in result.logs and result.final_message.startswith("QX basis done")


async def test_stop_after_basis_ends_the_trial_with_the_records(tmp_path):
    target = tmp_path / "work" / "output" / "r.json"
    record = {"id": "R1", "text": "QX feeder drop", "limit": "<= 3 %", "source": "criteria.pdf p4"}
    turns = [chat_sse(tool_call=("requirement", record), usage=(40_000, 0, 0)), bash(), chat_sse(text="QX summary")]
    env = {**CAP, "PLE_STOP_AFTER": "basis"}
    result, model, _ = await run_scripted(tmp_path, turns, f"Write `{target}`.", env=env)
    assert len(model.requests) == 3 and model.requests[-1]["tool_choice"] == "none"
    assert "Stage 3" not in str(model.requests[-1]["messages"])
    assert "ple: stop: after basis" in result.logs
    assert result.final_message.startswith("QX summary") and "R1" in result.final_message
