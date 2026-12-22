"""The ask review (`asks`): one clean side call at check names the instructions the deliverables leave
unanswered, the conclusions to try to disprove, and the documents they rely on that the task did not ship."""

import json

from ple import asks
from tests.sse import chat_sse
from tests.test_e2e_guard import run_scripted, write
from tests.test_e2e_states import last_user

REPORT = "# QX feeder review\n\n" + " ".join(f"Feeder QX-{n} is sized for its connected load." for n in range(30))
REPLY = {
    "missing": [{"ask": "state the voltage drop", "why": "no drop is given"}],
    "conclusions": [{"claim": "the feeder passes", "challenge": "the demand factor in the load list"}],
    "absent": ["Load study rev C"],
}


def is_side_call(request) -> bool:
    return "You review an engineer's deliverables" in str(request["messages"][0]["content"])


async def run(tmp_path, reply, report=REPORT, off=""):
    target = tmp_path / "work" / "out" / "review.md"
    turns = [write(target, report), chat_sse(text="done"), chat_sse(text=reply)]
    turns += [chat_sse(text="done again"), chat_sse(text="last"), chat_sse(text="very last")]
    env = {"PLE_OFF": ",".join(filter(None, ["provenance", off]))}
    return await run_scripted(tmp_path, turns, f"Write `{target}` reviewing the feeders.", env=env)


def note_after_side_call(model) -> str:
    at = next(i for i, r in enumerate(model.requests) if is_side_call(r))
    return last_user(model.requests[at + 1])


async def test_the_check_brief_carries_the_unanswered_asks(tmp_path):
    result, model, _ = await run(tmp_path, json.dumps(REPLY))
    asked = next(r for r in model.requests if is_side_call(r))
    assert "Write `" in asked["messages"][1]["content"] and "QX-29" in asked["messages"][1]["content"]
    note = note_after_side_call(model)
    assert "An independent read of your deliverables against the instructions found:" in note
    assert "- Not answered: state the voltage drop (no drop is given)" in note
    assert "Load study rev C" in note and "instead of assuming their content" in note
    assert "ple: asks: 1 missing, 1 conclusions, 1 absent" in result.logs


async def test_conclusions_come_with_a_challenge(tmp_path):
    _, model, _ = await run(tmp_path, json.dumps(REPLY))
    note = note_after_side_call(model)
    assert "try to prove it wrong" in note
    assert "- the feeder passes: check the demand factor in the load list" in note


async def test_a_malformed_reply_adds_nothing(tmp_path):
    _, model, _ = await run(tmp_path, "I think it is fine.")
    assert all("An independent read" not in last_user(r) for r in model.requests if not is_side_call(r))


async def test_the_review_runs_once(tmp_path):
    _, model, _ = await run(tmp_path, json.dumps(REPLY))
    assert sum(1 for r in model.requests if is_side_call(r)) == 1


async def test_a_short_deliverable_gets_no_review(tmp_path):
    _, model, _ = await run(tmp_path, json.dumps(REPLY), report="# QX\n\nShort note.")
    assert not any(is_side_call(r) for r in model.requests)


async def test_asks_off_makes_no_side_call(tmp_path):
    _, model, _ = await run(tmp_path, json.dumps(REPLY), off="asks")
    assert not any(is_side_call(r) for r in model.requests)


def test_the_reply_is_rendered_within_its_limits():
    many = {
        "missing": [{"ask": f"ask {n}", "why": "w"} for n in range(9)],
        "conclusions": [{"claim": f"c{n}", "challenge": "x"} for n in range(5)],
        "absent": [f"doc {n}" for n in range(8)],
    }
    text = asks.render(many)
    assert text.count("- Not answered:") == asks.MAX_MISSING
    assert text.count(": check x") == asks.MAX_CONCLUSIONS
    assert "doc 4" in text and "doc 5" not in text
    assert asks.render({"missing": [], "conclusions": [], "absent": []}) == ""


async def test_a_failing_read_back_loses_only_the_review(monkeypatch):
    from ple import guard, orchestrator

    async def broken(session):
        raise RuntimeError("file too large to read")

    class Trial:
        pass

    monkeypatch.setattr(guard, "deliverable_texts", broken)
    monkeypatch.setattr(guard, "task_files", lambda session: [])
    assert await orchestrator._ask_review(Trial(), []) == ""


async def test_one_unreadable_deliverable_leaves_the_others(monkeypatch):
    from types import SimpleNamespace

    from ple import domain
    from ple.readback import Content

    async def worker(state, session, path, target):
        raise RuntimeError("file too large to read")

    monkeypatch.setattr(domain, "_in_worker", worker)
    monkeypatch.setattr(domain, "state_for", lambda session: SimpleNamespace(workers=object()))
    line = SimpleNamespace(content={"/w/big.pdf": Content(text=""), "/w/note.md": Content(text="Panel QX-1.")})
    assert await domain.deliverable_texts(object(), [line]) == {"/w/note.md": "Panel QX-1."}
