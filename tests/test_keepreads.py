"""Tool outputs a compaction cuts, saved word for word in the task container and listed in the notes (`keepreads`)."""

import pytest

from ple import keepreads, spill
from tests.container import SandboxContainer
from tests.sse import chat_sse
from tests.test_closing import SMALL_CONTEXT, is_notes_request, long_conversation
from tests.test_e2e_guard import run_scripted


class Session(SandboxContainer):
    pass


class Broken(SandboxContainer):
    async def write_file(self, path, data, append=False):
        raise OSError("disk full")


@pytest.fixture
def out_dir(tmp_path, monkeypatch):
    folder = tmp_path / "outputs"
    monkeypatch.setattr(spill, "OUT_DIR", str(folder))
    return folder


def call(cid, name, arguments):
    return {
        "role": "assistant",
        "content": None,
        "tool_calls": [{"id": cid, "type": "function", "function": {"name": name, "arguments": arguments}}],
    }


def result(cid, content):
    return {"role": "tool", "tool_call_id": cid, "content": content}


TABLE = "".join(f"QX-{n:03d} feeder {n * 7} m\n" for n in range(1, 40))


def cut_turns():
    return [
        {"role": "system", "content": "sys"},
        {"role": "user", "content": "task"},
        call("a", "bash", '{"command": "cat lengths.txt"}'),
        result("a", TABLE),
        call("b", "bash", '{"command": "true"}'),
        result("b", "exit code 0\n(no output)"),
        call("c", "read_file", '{"path": "/w/spec.txt"}'),
        result("c", "spec " * 100),
    ]


async def test_compaction_saves_the_cut_outputs_word_for_word(tmp_path, out_dir):
    session = Session(tmp_path)
    index = await keepreads.keep(session, cut_turns())
    (saved,) = sorted(out_dir.iterdir())
    text = saved.read_text()
    assert TABLE in text
    assert '# bash {"command": "cat lengths.txt"}' in text
    assert "(no output)" not in text  # too short to be worth keeping
    assert str(saved) in index


async def test_the_notes_list_the_saved_outputs(tmp_path, out_dir):
    session = Session(tmp_path)
    index = await keepreads.keep(session, cut_turns())
    assert index.startswith("\n\nEarlier tool outputs, saved word for word")
    assert 'bash {"command": "cat lengths.txt"}' in index
    assert "/w/spec.txt (read_file: the file itself)" in index


async def test_a_new_conversation_s_outputs_are_saved_under_the_same_call_ids(tmp_path, out_dir):
    session = Session(tmp_path)
    await keepreads.keep(session, cut_turns())
    keepreads.new_conversation(session)
    turns = [{**m, "content": m["content"].replace("QX", "QY")} if m.get("role") == "tool" else m for m in cut_turns()]
    index = await keepreads.keep(session, turns)
    first, second = sorted(out_dir.iterdir())
    assert "QX-001" in first.read_text() and "QY-001" in second.read_text()
    assert str(second) in index and str(first) not in index


async def test_an_output_is_saved_once(tmp_path, out_dir):
    session = Session(tmp_path)
    await keepreads.keep(session, cut_turns())
    again = await keepreads.keep(session, cut_turns())
    assert len(list(out_dir.iterdir())) == 1
    assert "cat lengths.txt" in again  # still listed for the new notes


async def test_saved_outputs_stop_at_the_storage_cap(tmp_path, out_dir, monkeypatch):
    monkeypatch.setattr(keepreads, "MAX_BYTES", 500)
    session = Session(tmp_path)
    index = await keepreads.keep(session, cut_turns())
    assert not out_dir.exists() or not list(out_dir.iterdir())
    assert "storage cap" in index


async def test_a_failed_write_leaves_the_notes_alone(tmp_path, out_dir):
    assert await keepreads.keep(Broken(tmp_path), cut_turns()) == ""


async def test_keepreads_off_leaves_compaction_unchanged(tmp_path, out_dir, monkeypatch):
    monkeypatch.setenv("PLE_OFF", "keepreads")
    assert await keepreads.keep(Session(tmp_path), cut_turns()) == ""
    assert keepreads.notes_prompt("Write notes.") == "Write notes."
    assert not out_dir.exists()


async def test_the_notes_prompt_asks_for_exact_values(tmp_path):
    turns = long_conversation(chat_sse(text="QX notes"), chat_sse(text="done"))
    outs = tmp_path / "work" / "ple-outputs"  # the local sandbox writes only inside its folder
    env = {**SMALL_CONTEXT, "PLE_OUTPUTS_DIR": str(outs)}
    _, model, _ = await run_scripted(tmp_path, turns, "Answer the question.", env=env)
    asked = next(r for r in model.requests if is_notes_request(r))
    assert keepreads.KEEP_EXACT in asked["messages"][-1]["content"]
    after = model.requests[-1]
    notes = next(str(m["content"]) for m in after["messages"] if str(m["content"]).startswith("Your notes"))
    assert "Earlier tool outputs, saved word for word" in notes
    assert str(outs / "read-001.txt") in notes and "x" * 700 in (outs / "read-001.txt").read_text()


async def test_a_trim_saves_what_it_cuts(tmp_path):
    from tests.test_closing import long_conversation

    outputs = tmp_path / "work" / "ple-outputs"
    env = {**SMALL_CONTEXT, "PLE_OFF": "cache", "PLE_OUTPUTS_DIR": str(outputs)}
    result, model, _ = await run_scripted(tmp_path, long_conversation(chat_sse(text="done")), "Answer.", env=env)
    assert any(line.startswith("context: cut") for line in result.logs)
    (saved,) = sorted(outputs.iterdir())
    assert "x" * 700 in saved.read_text()
    trimmed = [m["content"] for m in model.requests[-1]["messages"] if "removed to save context" in str(m["content"])]
    assert trimmed and all(str(saved) in content for content in trimmed)
