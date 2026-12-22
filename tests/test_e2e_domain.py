"""The domain layer inside the sample harness, run as a subprocess against a scripted model."""

import json

from ple.switches import SWITCHES
from tests.sse import chat_sse
from tests.test_e2e_guard import run_scripted, write

PLAIN = ["bash", "read_file", "write_file", "edit_file"]


def project(tmp_path):
    root = tmp_path / "work"
    (root / "specs").mkdir(parents=True)
    (root / "specs" / "Pump_Spec_RevA.txt").write_text("flow 100 gpm")
    (root / "specs" / "Pump_Spec_RevB.txt").write_text("flow 120 gpm")
    return root


def tool_names(request):
    return [t["function"]["name"] for t in request.get("tools", [])]


async def test_the_first_message_carries_the_register(tmp_path):
    root = project(tmp_path)
    instruction = f"Write `{root}/out/pumps.csv`."
    _, model, _ = await run_scripted(tmp_path, [chat_sse(text="done")], instruction)
    first = model.requests[0]["messages"][1]["content"]
    assert first.startswith(instruction)
    assert "specs/Pump_Spec_RevB.txt: latest of 2 versions (older: specs/Pump_Spec_RevA.txt)" in first
    assert "Take values only from current documents" in model.requests[0]["messages"][0]["content"]


async def test_guard_off_sends_the_plain_sample_prompts(tmp_path):
    root = project(tmp_path)
    instruction = f"Write `{root}/out/pumps.csv`."
    _, model, _ = await run_scripted(
        tmp_path, [chat_sse(text="done")], instruction, env={"PLE_OFF": "guard,issue,audit,nudge"}
    )
    messages = model.requests[0]["messages"]
    assert "Engineering records" not in messages[0]["content"]
    assert messages[1]["content"] == instruction
    assert tool_names(model.requests[0]) == PLAIN


async def test_guard_off_sends_no_cards(tmp_path):
    root = project(tmp_path)
    instruction = (
        "Size the feeder conductors for panel QX-2, check the voltage drop on each branch circuit and the breaker"
        f" ratings; write `{root}/out/feeders.csv`."
    )
    _, model, _ = await run_scripted(
        tmp_path, [chat_sse(text="done")], instruction, env={"PLE_OFF": "guard,issue,audit,nudge"}
    )
    assert model.requests[0]["messages"][1]["content"] == instruction


def last_user(request):
    return [m for m in request["messages"] if m["role"] == "user"][-1]["content"]


async def test_the_pre_finish_note_names_columns_and_the_checklist(tmp_path):
    root = project(tmp_path)
    target = root / "out" / "pumps.csv"
    instruction = (
        f"1. Write `{target}` with columns `pump_id` and `flow_gpm`.\n"
        "2. Name the pump spec you used in a `basis` column.\n"
        "3. Keep one row per pump.\n"
    )
    turns = [
        write(target, "pump_id,flow,basis\nP-1,120,Pump_Spec_RevA.txt\n"),
        chat_sse(text="done"),
        chat_sse(text="done again"),
        chat_sse(text="done at last"),
    ]
    result, model, _ = await run_scripted(tmp_path, turns, instruction)
    assert len(model.requests) == 4
    note = last_user(model.requests[2])
    assert f"{target}: has no column `flow_gpm`" in note
    assert "superseded" not in note
    assert "\nC1. Write `" in note and "\nC3. Keep one row per pump." in note
    again = last_user(model.requests[3])
    assert again.startswith("These problems remain in the issued files. Fix only these, then answer again.")
    assert f"{target}: has no column `flow_gpm`" in again
    assert "\nC1. Write `" not in again
    assert result.final_message.startswith("done at last")
    # the trial's log says what the model was told, so a reader can see whether it acted on it
    told = [line for line in result.logs if line.startswith(("ple: problem: ", "ple: finding: "))]
    assert any("has no column `flow_gpm`" in line for line in told)
    assert not any("superseded" in line for line in told)


async def test_with_the_states_off_the_pre_finish_note_is_sent_once(tmp_path):
    root = project(tmp_path)
    target = root / "out" / "pumps.csv"
    instruction = f"1. Write `{target}` with columns `pump_id` and `flow_gpm`.\n2. Keep one row per pump.\n"
    turns = [write(target, "pump_id,flow\nP-1,120\n"), chat_sse(text="done"), chat_sse(text="done again")]
    result, model, _ = await run_scripted(tmp_path, turns, instruction, env={"PLE_OFF": "states"})
    assert len(model.requests) == 3
    assert f"{target}: has no column `flow_gpm`" in last_user(model.requests[2])
    assert result.final_message.startswith("done again")


async def test_no_coverage_pass_when_the_task_has_one_ask(tmp_path):
    root = project(tmp_path)
    target = root / "out" / "pumps.csv"
    instruction = f"Write `{target}` with columns `pump_id` and `flow_gpm`."
    turns = [write(target, "pump_id,flow_gpm\nP-1,120\n"), chat_sse(text="done")]
    _, model, _ = await run_scripted(tmp_path, turns, instruction)
    assert len(model.requests) == 2


async def test_a_task_without_files_still_gets_the_coverage_pass(tmp_path):
    project(tmp_path)
    instruction = "Reply to the client.\n\n- Confirm the outage window.\n- Name the switching steps.\n"
    _, model, _ = await run_scripted(tmp_path, [chat_sse(text="done"), chat_sse(text="done again")], instruction)
    assert len(model.requests) == 2
    assert last_user(model.requests[1]).endswith("C1. Confirm the outage window.\nC2. Name the switching steps.")


def tool_results(request):
    return [m["content"] for m in request["messages"] if m["role"] == "tool"]


async def test_requirement_and_check_tools_round_trip(tmp_path):
    project(tmp_path)
    turns = [
        chat_sse(tool_call=("requirement", {"id": "R1", "text": "voltage drop", "limit": "<= 3 %"})),
        chat_sse(tool_call=("check", {"id": "R1", "values": ["2.5 %", "3.4 %"]})),
        chat_sse(text="done"),
    ]
    _, model, _ = await run_scripted(tmp_path, turns, "Size the feeders.")
    assert {"requirement", "check"} <= set(tool_names(model.requests[0]))
    results = tool_results(model.requests[2])
    assert results[0].startswith("Recorded R1: <= 3 % (hard, confirmed).")
    assert results[1].startswith("R1 <= 3 %: not met (1 of 2 values)")
    system = model.requests[0]["messages"][0]["content"]
    assert "- requirement: record each requirement" in system and "- check: test values" in system


async def test_reqs_switch_off_hides_the_tools(tmp_path):
    project(tmp_path)
    _, model, _ = await run_scripted(tmp_path, [chat_sse(text="done")], "Size the feeders.", env={"PLE_OFF": "reqs"})
    kb = ["kb_search", "kb_read", "kb_table", "kb_refs", "kb_view_page", "kb_count"]
    records = ["calc", "calc_sheet", "decide", "checker"]
    assert tool_names(model.requests[0]) == [*PLAIN, *records, *kb, "delegate"]
    assert "- requirement:" not in model.requests[0]["messages"][0]["content"]


async def test_open_requirements_reach_the_note_and_the_final_message(tmp_path):
    root = project(tmp_path)
    target = root / "out" / "pumps.csv"
    record = {"id": "R1", "text": "Pump flow", "limit": ">= 100 gpm", "where": "out/pumps.csv#flow_gpm"}
    turns = [
        chat_sse(tool_call=("requirement", record)),
        write(target, "pump_id,flow_gpm\nP-1,120\nP-2,90\n"),
        chat_sse(text="done"),
        chat_sse(text="done"),
    ]
    result, model, _ = await run_scripted(tmp_path, turns, f"Write `{target}`.")
    assert "R1 >= 100 gpm: not met at out/pumps.csv#flow_gpm: row 3: 90" in last_user(model.requests[3])
    assert "\nRequirements:\n- R1 Pump flow >= 100 gpm: not met" in result.final_message


async def test_calc_result_reported_wrongly_is_found(tmp_path):
    root = project(tmp_path)
    target = root / "out" / "r.json"
    calc = {
        "label": "drop",
        "expression": "2 * L * I * R",
        "inputs": ["L = 250 ft", "I = 120 A", "R = 0.1236 ohm/kft"],
        "unit": "V",
        "where": "out/r.json#drop_v",
    }
    turns = [
        chat_sse(tool_call=("calc", calc)),
        write(target, '{"drop_v": 7.9}'),
        chat_sse(text="done"),
        chat_sse(text="ok"),
    ]
    _, model, _ = await run_scripted(tmp_path, turns, f"Write `{target}`.")
    assert tool_results(model.requests[1])[0].startswith("K1 drop = 7.416 V")
    assert "K1 drop = 7.416 V but out/r.json#drop_v shows 7.9" in last_user(model.requests[3])


ALL_OFF = ",".join(SWITCHES)


async def test_all_switches_off_matches_the_plain_sample(tmp_path):
    runs = []
    for n, off in enumerate((ALL_OFF, "guard,issue,audit,nudge")):
        base = tmp_path / f"run{n}"
        root = project(base)
        target = root / "out" / "pumps.csv"
        instruction = f"1. Write `{target}` with columns `pump_id` and `flow_gpm`.\n2. Cite the spec.\n3. Be brief.\n"
        turns = [write(target, "pump_id,flow\nP-1,120\n"), chat_sse(text="done")]
        result, model, _ = await run_scripted(base, turns, instruction, env={"PLE_OFF": off})
        runs.append((result, [(r["messages"], r.get("tools")) for r in model.requests], str(root)))
    (all_off, all_requests, root_a), (_, plain_requests, root_b) = runs
    assert json.dumps(all_requests).replace(root_a, "ROOT") == json.dumps(plain_requests).replace(root_b, "ROOT")
    assert tool_names({"tools": all_requests[0][1]}) == PLAIN
    assert len(all_requests) == 2
    assert all_off.final_message == "done"
    assert not [line for line in all_off.logs if line.startswith("ple:")]
    assert all_requests[0][0][1]["content"].replace(root_a, "ROOT").startswith("1. Write `ROOT/out/pumps.csv`")
    assert all_requests[0][0][1]["content"].endswith("3. Be brief.\n")


async def test_all_switches_off_wraps_up_as_the_plain_sample_does(tmp_path):
    """Past the compaction point the sample trims old tool results in place and asks for no notes."""
    turns = [chat_sse(tool_call=("bash", {"command": "python3 -c \"print('x' * 700)\""})) for _ in range(13)]
    turns.append(chat_sse(tool_call=("bash", {"command": "true"}), usage=(3_000, 10, 0)))
    turns.append(chat_sse(text="done"))
    env = {"PLE_OFF": ALL_OFF, "COMPACT_AT_TOKENS": "2000"}
    result, model, _ = await run_scripted(tmp_path, turns, "Answer the question.", env=env)
    assert "context: cut 2 old tool results" in result.logs
    assert not [line for line in result.logs if line.startswith("ple:")]
    assert {r["tool_choice"] for r in model.requests} == {"auto"}
    assert result.final_message == "done"


async def test_a_requirement_fixed_after_the_note_reads_met_in_the_final_message(tmp_path):
    root = project(tmp_path)
    target = root / "out" / "pumps.csv"
    record = {"id": "R1", "text": "Pump flow", "limit": ">= 100 gpm", "where": "out/pumps.csv#flow_gpm"}
    turns = [
        chat_sse(tool_call=("requirement", record)),
        write(target, "pump_id,flow_gpm\nP-1,120\nP-2,90\n"),
        chat_sse(text="done"),
        write(target, "pump_id,flow_gpm\nP-1,120\nP-2,110\n"),
        chat_sse(text="fixed"),
    ]
    result, model, _ = await run_scripted(tmp_path, turns, f"Write `{target}`.")
    assert "not met at out/pumps.csv#flow_gpm" in last_user(model.requests[3])
    assert "\n- R1 Pump flow >= 100 gpm: met, checked at out/pumps.csv#flow_gpm" in result.final_message


async def test_a_requirement_that_ends_not_checked_is_logged_with_the_reason(tmp_path):
    root = project(tmp_path)
    target = root / "out" / "pumps.csv"
    record = {"id": "R1", "text": "Pump flow", "limit": ">= 100 gpm", "where": "out/flows.csv#flow_gpm"}
    turns = [
        chat_sse(tool_call=("requirement", record)),
        write(target, "pump_id,flow_gpm\nP-1,120\n"),
        chat_sse(text="done"),
        chat_sse(text="done"),
    ]
    result, _, _ = await run_scripted(tmp_path, turns, f"Write `{target}`.")
    assert "\nRequirements:\n- R1 Pump flow >= 100 gpm: not checked" in result.final_message
    logged = [line for line in result.logs if line.startswith("ple: unchecked")]
    assert len(logged) == 1
    assert logged[0].startswith("ple: unchecked: R1: out/flows.csv is missing; the deliverables are: ")


async def test_the_short_note_switch_decides_whether_an_unchecked_requirement_reaches_the_model(tmp_path):
    async def arm(name, off):
        root = project(tmp_path / name)
        target = root / "out" / "pumps.csv"
        turns = [
            chat_sse(tool_call=("requirement", {"id": "R1", "text": "Pump flow", "limit": ">= 100 gpm"})),
            write(target, "pump_id,flow_gpm\nP-1,120\n"),
            *[chat_sse(text="done") for _ in range(3)],
        ]
        env = {"PLE_OFF": off} if off else None
        result, model, _ = await run_scripted(tmp_path / name, turns, f"Write `{target}`.", env=env)
        told = [n for n, r in enumerate(model.requests) if "R1 >= 100 gpm has not been checked" in last_user(r)]
        return result, told

    short, told = await arm("short", "")
    assert told == []
    assert "\nRequirements:\n- R1 Pump flow >= 100 gpm: not checked" in short.final_message
    long, told = await arm("long", "shortnote")
    assert told == [3, 4]
    assert "\nRequirements:\n- R1 Pump flow >= 100 gpm: not checked" in long.final_message


async def test_the_resolve_switch_decides_whether_a_bare_name_is_found_in_the_delivered_zip(tmp_path):
    async def arm(name, off):
        root = project(tmp_path / name)
        target = root / "out" / "pack.zip"
        build = (
            f"mkdir -p {root}/out && cd {root}/out && printf 'run,drop_pct\\nA,2.1\\n' > wire.csv"
            " && python3 -c \"import zipfile; zipfile.ZipFile('pack.zip', 'w').write('wire.csv')\" && rm wire.csv"
        )
        record = {"id": "R1", "text": "drop", "limit": "<= 3 %", "where": "wire.csv#drop_pct"}
        turns = [
            chat_sse(tool_call=("bash", {"command": build})),
            chat_sse(tool_call=("requirement", record)),
            chat_sse(tool_call=("check", {"id": "R1"})),
            *[chat_sse(text="done") for _ in range(3)],
        ]
        env = {"PLE_OFF": off} if off else None
        _, model, _ = await run_scripted(tmp_path / name, turns, f"Write `{target}`.", env=env)
        return tool_results(model.requests[3])[-1]

    assert (await arm("on", "")).startswith("R1 <= 3 %: met")
    assert (await arm("off", "resolve")).startswith("error: cannot read wire.csv#drop_pct: wire.csv is missing\n")


async def test_the_toolbelt_is_uploaded_and_announced(tmp_path):
    project(tmp_path)
    tools = tmp_path / "ple-tools"
    _, model, _ = await run_scripted(tmp_path, [chat_sse(text="done")], "Size the feeders.")
    system = model.requests[0]["messages"][0]["content"]
    assert f"sys.path.insert(0, {str(tools)!r})" in system
    assert "from ple_checks import compare, clearance" in system and "from ple_solvers import route" in system
    assert (tools / "ple_checks" / "limits.py").exists()
    _, model, _ = await run_scripted(
        tmp_path, [chat_sse(text="done")], "Size the feeders.", env={"PLE_OFF": "checks,solvers"}
    )
    assert "Python helpers" not in model.requests[0]["messages"][0]["content"]


async def test_checker_result_reaches_the_final_message(tmp_path):
    project(tmp_path)
    tools = tmp_path / "ple-tools"
    script = (
        f"import sys; sys.path.insert(0, {str(tools)!r}); import ple_checks;"
        " ple_checks.compare('3.4 %', '<= 3 %', rid='R1')"
    )
    turns = [
        chat_sse(tool_call=("requirement", {"id": "R1", "text": "Feeder voltage drop", "limit": "<= 3 %"})),
        chat_sse(tool_call=("bash", {"command": f'python3 -c "{script}"'})),
        chat_sse(text="done"),
        chat_sse(text="done"),
    ]
    result, _, _ = await run_scripted(tmp_path, turns, "Size the feeders.")
    assert "Not closed: R1 not met (checker: compare 3.4 % does not meet <= 3 %)." in result.final_message


async def test_calc_sheet_goes_through_the_issue_desk(tmp_path):
    root = project(tmp_path)
    target = root / "out" / "calcs.md"
    calc = {"label": "Slab area", "expression": "a * b", "inputs": ["a = 30 ft", "b = 40 ft"], "unit": "ft2"}
    turns = [
        chat_sse(tool_call=("calc", calc)),
        chat_sse(tool_call=("calc_sheet", {"save_to": str(target)})),
        chat_sse(text="done"),
        chat_sse(text="ok"),
    ]
    _, model, _ = await run_scripted(tmp_path, turns, f"Write the calculations to `{target}`.")
    assert tool_results(model.requests[2])[-1].startswith(f"calc sheet of 1 calculation: issued {target}")
    assert target.read_text().splitlines()[2] == "| K1 | Slab area | a * b | a = 30 ft, b = 40 ft |  | 1200 ft2 |"


async def test_compaction_notes_carry_the_records(tmp_path):
    from tests.test_closing import SMALL_CONTEXT, long_conversation

    record = {"id": "R1", "text": "feeder drop", "limit": "<= 3 %", "source": "criteria.pdf p4"}
    turns = [
        chat_sse(tool_call=("requirement", record)),
        *long_conversation(chat_sse(text="notes"), chat_sse(text="done")),
    ]
    result, model, _ = await run_scripted(tmp_path, turns, "Answer the question.", env=SMALL_CONTEXT)
    notes = [
        str(m["content"]) for r in model.requests for m in r["messages"] if str(m["content"]).startswith("Your notes")
    ]
    assert notes, result.logs
    assert notes[-1].endswith(
        "\nnotes\n\nRecords the harness keeps (they survive this compaction):\n- R1 hard feeder drop <= 3 % (criteria.pdf p4)"
    )
