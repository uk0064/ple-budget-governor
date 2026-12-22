"""The source check inside the sample harness: the pre-finish note names what no project file holds."""

from tests.sse import chat_sse
from tests.test_e2e_guard import run_scripted, write
from tests.test_e2e_states import last_user

REPORT = "# Feeder note\n\nPanel DP-9 feeds unit AHU-1 under licence LIC-48213.\n"


def project(tmp_path):
    root = tmp_path / "work"
    (root / "input").mkdir(parents=True)
    (root / "input" / "panel.txt").write_text("Panel DP-2 feeds AHU-1. Licence LIC-20417 applies to the work.")
    return root


async def run(tmp_path, off=""):
    root = project(tmp_path)
    target = root / "out" / "note.md"
    turns = [write(target, REPORT), chat_sse(text="done"), chat_sse(text="done again"), chat_sse(text="last")]
    env = {"PLE_OFF": off} if off else None
    return await run_scripted(tmp_path, turns, f"Write `{target}` about the feeder.", env=env)


async def test_the_check_note_lists_unsourced_identifiers(tmp_path):
    result, model, _ = await run(tmp_path)
    note = last_user(model.requests[2])
    assert "not found in any project file" in note
    assert "DP-9" in note and "LIC-48213" in note and "AHU-1" not in note.split("not found")[1].split(".")[0]
    assert any(line.startswith("ple: provenance: ") for line in result.logs)


async def test_the_check_note_has_no_source_check_with_provenance_off(tmp_path):
    _, model, _ = await run(tmp_path, off="provenance")
    assert all("not found in any project file" not in last_user(r) for r in model.requests[1:])


async def test_the_index_is_built_without_its_tools(tmp_path):
    _, model, _ = await run(tmp_path, off="kb")
    names = [t["function"]["name"] for t in model.requests[0].get("tools", [])]
    assert not [n for n in names if n.startswith("kb_")]
    assert "Project index" not in str(model.requests[0]["messages"][0]["content"])
    assert "DP-9" in last_user(model.requests[2])


async def test_an_item_is_reported_once(tmp_path):
    _, model, _ = await run(tmp_path)
    assert "DP-9" in last_user(model.requests[2])
    assert all("DP-9" not in last_user(r) for r in model.requests[3:])


async def test_without_project_text_there_is_no_source_check(tmp_path):
    target = tmp_path / "work" / "out" / "note.md"
    turns = [write(target, REPORT), chat_sse(text="done"), chat_sse(text="done again")]
    _, model, _ = await run_scripted(tmp_path, turns, f"Write `{target}` about the feeder.")
    assert all("not found in any project file" not in last_user(r) for r in model.requests[1:])


async def test_source_lines_found_at_qa_send_no_return(tmp_path):
    root = project(tmp_path)
    target = root / "out" / "note.md"
    turns = [write(target, REPORT), chat_sse(text="done"), write(target, REPORT + "Spare panel DP-7.\n")]
    turns += [chat_sse(text="done again"), chat_sse(text="last"), chat_sse(text="very last")]
    result, model, _ = await run_scripted(tmp_path, turns, f"Write `{target}` about the feeder.")
    assert "ple: return: compute, QA" not in result.logs
    notes = [last_user(r) for r in model.requests if "not found in any project file" in last_user(r)]
    assert notes and all("DP-7" not in note for note in notes)  # found only at QA, so never sent
