"""The closing summary and the compaction notes, asked for without giving up the prompt cache."""

import asyncio
import re

from ple import closing, trace
from ple.switches import SWITCHES
from tests.model_server import Slow
from tests.sse import chat_sse
from tests.test_e2e_guard import run_scripted, write

OVER_CAP = {"TOKEN_BUDGET": "0.01"}


def costly_write(target, content):
    """A write whose usage alone passes a one-cent cap."""
    return chat_sse(tool_call=("write_file", {"path": str(target), "content": content}), usage=(100, 1_000, 0))


async def test_the_summary_call_keeps_tools_on(tmp_path):
    target = tmp_path / "work" / "output" / "r.json"
    turns = [costly_write(target, '{"a": 1}'), chat_sse(text="summary")]
    result, model, _ = await run_scripted(tmp_path, turns, f"Write `{target}`.", env=OVER_CAP)
    first, second = model.requests
    assert second["tool_choice"] == "auto"
    assert second["tools"] == first["tools"]
    assert second["messages"][: len(first["messages"])] == first["messages"]
    assert second["messages"][-1]["content"].endswith("the key results. Tools are closed: answer in text.")
    assert result.final_message.startswith("summary")
    assert "ple: summary: text on try 1" in result.logs


async def test_a_tool_call_instead_of_a_summary_is_refused_and_asked_again(tmp_path):
    target = tmp_path / "work" / "output" / "r.json"
    turns = [costly_write(target, '{"a": 1}'), write(target, '{"a": 2}'), chat_sse(text="summary")]
    result, model, _ = await run_scripted(tmp_path, turns, f"Write `{target}`.", env=OVER_CAP)
    assert target.read_text() == '{"a": 1}'
    assert model.requests[2]["messages"][-1] == {"role": "tool", "tool_call_id": "call_1", "content": closing.CLOSED}
    assert model.requests[2]["tool_choice"] == "auto"
    assert result.final_message.startswith("summary")
    assert "ple: summary: text on try 2" in result.logs


async def test_after_two_refusals_tools_are_turned_off(tmp_path):
    target = tmp_path / "work" / "output" / "r.json"
    turns = [costly_write(target, '{"a": 1}'), write(target, '{"a": 2}'), write(target, '{"a": 3}')]
    result, model, _ = await run_scripted(
        tmp_path, [*turns, chat_sse(text="summary")], f"Write `{target}`.", env=OVER_CAP
    )
    assert [r["tool_choice"] for r in model.requests] == ["auto", "auto", "auto", "none"]
    assert target.read_text() == '{"a": 1}'
    assert result.final_message.startswith("summary")


async def test_no_summary_after_three_tries_still_ends_in_done(tmp_path):
    target = tmp_path / "work" / "output" / "r.json"
    turns = [costly_write(target, '{"a": 1}'), write(target, '{"a": 2}'), write(target, '{"a": 3}'), chat_sse(text="")]
    result, _, _ = await run_scripted(tmp_path, turns, f"Write `{target}`.", env=OVER_CAP)
    assert result.ended_by == "done"
    assert "The model gave no final summary." in result.final_message
    assert "ple: summary: no text after 3 tries" in result.logs


async def test_an_empty_reply_goes_straight_to_the_call_with_tools_off(tmp_path):
    target = tmp_path / "work" / "output" / "r.json"
    turns = [costly_write(target, '{"a": 1}'), chat_sse(text=""), chat_sse(text="summary")]
    result, model, _ = await run_scripted(tmp_path, turns, f"Write `{target}`.", env=OVER_CAP)
    assert [r["tool_choice"] for r in model.requests] == ["auto", "auto", "none"]
    assert result.final_message.startswith("summary")


async def test_cache_off_restores_the_sample_summary_call(tmp_path):
    target = tmp_path / "work" / "output" / "r.json"
    turns = [costly_write(target, '{"a": 1}'), chat_sse(text="summary")]
    result, model, _ = await run_scripted(tmp_path, turns, f"Write `{target}`.", env={**OVER_CAP, "PLE_OFF": "cache"})
    assert model.requests[1]["tool_choice"] == "none"
    assert model.requests[1]["messages"][-1]["content"].endswith("the key results.")
    assert result.final_message.startswith("summary")


class Reply:
    def __init__(self, text="", calls=None):
        self.text, self.calls = text, calls or {}

    def message(self):
        return {"role": "assistant", "content": self.text or None, "tool_calls": list(self.calls.values())}


class Session:
    def __init__(self):
        self.lines = []

    async def log(self, text):
        self.lines.append(text)


class Agent:
    def __init__(self, replies):
        self.replies, self.messages, self.session, self.choices = list(replies), [], Session(), []

    async def complete(self, tool_choice="auto", reserve=None, head=None):
        self.choices.append(tool_choice)
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply


def tidy(call):
    """Stands in for the loop's own argument check: arguments that are not a JSON object become {}."""
    if not str(call.get("arguments", "")).endswith("}"):
        call["arguments"] = "{}"


def ask(agent, at_cap=True):
    return closing.summary(agent, "Stop.", 0, str.strip, tidy, at_cap)


async def test_text_beside_a_tool_call_is_not_the_summary():
    call = {"id": "c1", "name": "bash", "arguments": "{}"}
    agent = Agent([Reply("Let me write the last file first.", {"c1": call}), Reply("All files are written.")])
    assert await ask(agent) == "All files are written."
    assert agent.choices == ["auto", "auto"]
    assert agent.messages[-1] == {"role": "tool", "tool_call_id": "c1", "content": closing.CLOSED}


async def test_only_lines_beside_tool_calls_means_no_summary():
    replies = [Reply(f"Step {n} first.", {"c": {"id": "c", "name": "bash", "arguments": "{}"}}) for n in range(2)]
    agent = Agent([*replies, Reply("")])
    assert await ask(agent) == ""
    assert agent.choices == ["auto", "auto", "none"]
    assert trace.counts(agent.session) == {"summary": 1}


async def test_a_refused_call_goes_back_with_arguments_an_endpoint_accepts():
    cut_off = {"id": "c1", "name": "write_file", "arguments": '{"path": "out/r.json", "content": "{\\"a\\": 2'}
    agent = Agent([Reply("", {"c1": cut_off}), Reply("The summary.")])
    assert await ask(agent) == "The summary."
    assert agent.messages[1]["tool_calls"][0]["arguments"] == "{}"


async def test_out_of_time_leaves_the_summary_to_the_call_with_tools_off():
    agent = Agent([Reply("x")])
    assert await ask(agent, at_cap=False) is None
    assert (agent.messages, agent.choices) == ([], [])


async def test_a_failed_summary_call_is_logged_and_gives_no_text():
    agent = Agent([RuntimeError("endpoint gone")])
    assert await ask(agent) == ""
    assert agent.session.lines == ["ple: summary skipped: RuntimeError: endpoint gone"]


async def test_summary_with_cache_off_leaves_the_conversation_alone(monkeypatch):
    monkeypatch.setenv("PLE_OFF", "cache")
    agent = Agent([Reply("x")])
    assert await ask(agent) is None
    assert agent.messages == []
    assert trace.counts(agent.session) == {}


async def test_a_line_beside_a_tool_call_at_the_cap_is_not_the_final_message(tmp_path):
    target = tmp_path / "work" / "output" / "r.json"
    aside = chat_sse(tool_call=("write_file", {"path": str(target), "content": '{"a": 2}'}), say="One more file first.")
    turns = [costly_write(target, '{"a": 1}'), aside, chat_sse(text="The pump flows are in r.json.")]
    result, _, _ = await run_scripted(tmp_path, turns, f"Write `{target}`.", env=OVER_CAP)
    assert target.read_text() == '{"a": 1}'
    assert result.final_message.startswith("The pump flows are in r.json.")
    assert "ple: summary: text on try 2" in result.logs


async def test_arguments_cut_off_at_the_summary_are_sent_back_as_an_empty_object(tmp_path):
    target = tmp_path / "work" / "output" / "r.json"
    cut_off = chat_sse(tool_call=("write_file", '{"path": "out/r.json", "content": "{\\"a\\": 2'))
    turns = [costly_write(target, '{"a": 1}'), cut_off, chat_sse(text="summary")]
    result, model, _ = await run_scripted(tmp_path, turns, f"Write `{target}`.", env=OVER_CAP)
    [refused] = model.requests[2]["messages"][-2]["tool_calls"]
    assert refused["function"]["arguments"] == "{}"
    assert result.final_message.startswith("summary")


async def test_out_of_time_the_summary_is_asked_as_the_sample_asks_it(tmp_path):
    """The loop ends on time, not spend: one call with the tools off and the sample's own words, switches on or off."""

    async def arm(name, off):
        (tmp_path / name).mkdir()
        turns = [Slow(7, chat_sse(tool_call=("bash", {"command": "true"}))), chat_sse(text="summary")]
        return await run_scripted(
            tmp_path / name, turns, "Answer the question.", env={"PLE_OFF": off}, agent_timeout_sec=8
        )

    for result, model, _ in await asyncio.gather(arm("on", ""), arm("off", ",".join(SWITCHES))):
        assert [r["tool_choice"] for r in model.requests] == ["auto", "none"]
        asked = model.requests[1]["messages"][-1]["content"]
        assert asked.startswith("Time is almost up")
        assert asked.endswith("answer with your final summary: what you delivered, where, and the key results.")
        assert result.final_message.startswith("summary")


# --- compaction ---

SMALL_CONTEXT = {"COMPACT_AT_TOKENS": "2000"}
TRIM_MARK = "[... removed to save context; run the tool again"


def long_bash(usage=(100, 20, 0)):
    return chat_sse(tool_call=("bash", {"command": "python3 -c \"print('x' * 700)\""}), usage=usage)


def long_conversation(*closing_turns):
    """Fourteen tool turns; the last reports a prompt over the compaction point."""
    return [long_bash() for _ in range(13)] + [long_bash((3_000, 10, 0)), *closing_turns]


def prefix_holds(earlier, later):
    return later["messages"][: len(earlier["messages"])] == earlier["messages"]


def is_notes_request(request):
    last = request["messages"][-1]
    return last["role"] == "user" and str(last["content"]).startswith("The conversation is getting long")


async def test_no_tool_result_is_trimmed_in_place(tmp_path):
    turns = long_conversation(chat_sse(text="notes"), chat_sse(text="done"))
    _, model, _ = await run_scripted(tmp_path, turns, "Answer the question.", env=SMALL_CONTEXT)
    assert not [r for r in model.requests if TRIM_MARK in str(r["messages"])]
    for n in range(1, 14):
        assert prefix_holds(model.requests[n - 1], model.requests[n])
    asked = model.requests[14]
    assert is_notes_request(asked)
    kept = asked["messages"][:-1]
    assert model.requests[13]["messages"][: len(kept)] == kept


async def test_the_notes_call_keeps_tools_on(tmp_path):
    turns = long_conversation(chat_sse(text="notes"), chat_sse(text="done"))
    result, model, _ = await run_scripted(tmp_path, turns, "Answer the question.", env=SMALL_CONTEXT)
    asked = model.requests[14]
    assert is_notes_request(asked)
    assert asked["tool_choice"] == "auto"
    assert asked["tools"] == model.requests[0]["tools"]
    assert asked["messages"][-1]["content"].endswith(" Do not call a tool: answer with the notes.")
    assert model.requests[15]["messages"][2]["content"].startswith("Your notes on the work so far")
    assert "ple: notes: auto" in result.logs
    assert result.final_message.startswith("done")


async def test_a_tool_call_instead_of_notes_falls_back_to_tools_off(tmp_path):
    turns = long_conversation(long_bash(), chat_sse(text="notes"), chat_sse(text="done"))
    result, model, _ = await run_scripted(tmp_path, turns, "Answer the question.", env=SMALL_CONTEXT)
    assert [r["tool_choice"] for r in model.requests[14:16]] == ["auto", "none"]
    assert is_notes_request(model.requests[15])
    assert not model.requests[15]["messages"][-1]["content"].endswith("answer with the notes.")
    assert model.requests[16]["messages"][2]["content"].startswith("Your notes on the work so far")
    assert "ple: notes: none" in result.logs
    assert len(result.usage) == 17


async def test_cache_off_trims_as_the_sample_does(tmp_path):
    turns = long_conversation(chat_sse(text="done"))
    result, model, _ = await run_scripted(
        tmp_path, turns, "Answer the question.", env={**SMALL_CONTEXT, "PLE_OFF": "cache"}
    )
    assert [r for r in model.requests if TRIM_MARK in str(r["messages"])]
    assert not [r for r in model.requests if is_notes_request(r)]
    assert "context: cut 2 old tool results" in result.logs


async def test_a_failed_notes_call_leaves_it_to_the_caller():
    class Streaming(Agent):
        async def stream(self, messages, tool_choice, reserve):
            raise RuntimeError("endpoint gone")

    agent = Streaming([])
    assert await closing.notes(agent, [{"role": "user", "content": "task"}], "Write notes.", 0, str.strip) is None
    assert agent.session.lines == ["ple: notes skipped: RuntimeError: endpoint gone"]


async def test_notes_with_cache_off_asks_nothing(monkeypatch):
    monkeypatch.setenv("PLE_OFF", "cache")

    class Streaming(Agent):
        async def stream(self, messages, tool_choice, reserve):
            raise AssertionError("no call expected")

    assert await closing.notes(Streaming([]), [], "Write notes.", 0, str.strip) is None


async def test_a_line_beside_a_tool_call_is_not_taken_as_the_notes(tmp_path):
    aside = chat_sse(tool_call=("bash", {"command": "true"}), say="Let me look at the pump file first.")
    turns = long_conversation(aside, chat_sse(text="The real notes."), chat_sse(text="done"))
    result, model, _ = await run_scripted(tmp_path, turns, "Answer the question.", env=SMALL_CONTEXT)
    assert [r["tool_choice"] for r in model.requests[14:16]] == ["auto", "none"]
    notes = model.requests[16]["messages"][2]["content"]
    assert notes.startswith("Your notes on the work so far") and notes.endswith("The real notes.")
    assert "ple: notes: none" in result.logs
    assert "ple: notes: auto" not in result.logs


async def test_notes_that_bring_nothing_are_not_asked_for_again_until_the_prompt_has_grown(tmp_path):
    empty, over = chat_sse(text=""), (3_000, 10, 0)
    turns = [long_bash() for _ in range(13)] + [long_bash(over), empty, empty]  # asked: tools on, then off
    turns += [long_bash(over), long_bash(over)]  # no larger than when the notes failed: not asked again
    turns += [long_bash((4_000, 10, 0)), chat_sse(text="done")]  # a quarter larger: old results are cut once
    result, model, _ = await run_scripted(tmp_path, turns, "Answer the question.", env=SMALL_CONTEXT)
    assert len([r for r in model.requests if is_notes_request(r)]) == 2
    assert len(model.requests) == 20
    assert [line for line in result.logs if re.fullmatch(r"context: cut \d+ old tool results", line)]
    assert [n for n, r in enumerate(model.requests) if TRIM_MARK in str(r["messages"])] == [19]
    assert result.final_message.startswith("done")


async def test_after_the_cut_the_notes_are_asked_for_again_when_the_prompt_is_still_too_long(tmp_path):
    empty, over = chat_sse(text=""), (3_000, 10, 0)
    turns = [long_bash() for _ in range(13)] + [long_bash(over), empty, empty]
    turns += [long_bash((4_000, 10, 0))]  # cut
    turns += [long_bash((4_100, 10, 0)), chat_sse(text="notes"), chat_sse(text="done")]  # asked again
    result, model, _ = await run_scripted(tmp_path, turns, "Answer the question.", env=SMALL_CONTEXT)
    assert [n for n, r in enumerate(model.requests) if is_notes_request(r)] == [14, 15, 18]
    assert model.requests[19]["messages"][2]["content"].startswith("Your notes on the work so far")
    assert result.final_message.startswith("done")


async def test_the_log_says_what_the_closing_summary_cost(tmp_path):
    target = tmp_path / "work" / "output" / "r.json"
    turns = [costly_write(target, '{"a": 1}'), chat_sse(text="summary", usage=(30_000, 2_000, 20_000))]
    result, _, _ = await run_scripted(tmp_path, turns, f"Write `{target}`.", env=OVER_CAP)
    # 10,000 tokens at the input price, 20,000 at the cached price and 2,000 at the output price
    assert "ple: summary-cost: $0.06, uncached 10000, cached 20000, output 2000" in result.logs


async def test_a_summary_that_took_two_calls_is_costed_as_both(tmp_path):
    target = tmp_path / "work" / "output" / "r.json"
    refused = chat_sse(tool_call=("write_file", {"path": str(target), "content": "{}"}), usage=(10_000, 1_000, 0))
    turns = [costly_write(target, '{"a": 1}'), refused, chat_sse(text="summary", usage=(12_000, 1_000, 10_000))]
    result, _, _ = await run_scripted(tmp_path, turns, f"Write `{target}`.", env=OVER_CAP)
    assert "ple: summary: text on try 2" in result.logs
    assert "ple: summary-cost: $0.07, uncached 12000, cached 10000, output 2000" in result.logs
