"""The sample harness with the guard wired in, run as a subprocess against replayed model turns."""

import json
import os

from devtools.fake_eval.sandbox import LocalSandbox
from devtools.fake_eval.session import run_task
from tests.helpers import free_port
from tests.model_server import ScriptedModel
from tests.sse import chat_sse, write_cassette
from tests.test_e2e_replay import start_serve


def switched(env: dict | None, check: bool) -> dict:
    """The trial's extra environment. Without `check` the independent check is off: its second conversation would
    ask for model turns that a test of the first one does not script."""
    env = dict(env or {})
    if not check:
        named = env.get("PLE_OFF", os.environ.get("PLE_OFF"))
        env["PLE_OFF"] = ",".join(filter(None, [named, "independent"]))
    return env


async def run_serve(tmp_path, turns, instruction, agent_timeout_sec=300, env=None, check=False):
    root = tmp_path / "work"
    root.mkdir(exist_ok=True)
    cassette = tmp_path / "c.jsonl"
    write_cassette(cassette, turns)
    port = free_port()
    extra = switched(env, check)
    env = {
        **os.environ,
        "PORT": str(port),
        "MODEL_BASE_URL": "http://replay.invalid/v1",
        "MODEL_API_KEY": "test",
        "MODEL_NAME": "gemini-4-neon",
        "PLE_CASSETTE": str(cassette),
        "PLE_CASSETTE_MODE": "replay",
        **extra,
    }
    proc, _ = await start_serve(env)
    try:
        result = await run_task(
            f"ws://127.0.0.1:{port}", instruction, LocalSandbox(root), agent_timeout_sec=agent_timeout_sec
        )
    finally:
        proc.terminate()
        log = (await proc.stdout.read()).decode()
        await proc.wait()
    return result, log


async def run_scripted(tmp_path, turns, instruction, env=None, agent_timeout_sec=300, mcp_servers=None, check=False):
    """Runs serve against a ScriptedModel, which records each request the harness sends; with `check` the
    independent check's second conversation follows the first."""
    root = tmp_path / "work"
    root.mkdir(exist_ok=True)
    model = ScriptedModel(turns)
    port = free_port()
    env = {
        **{k: v for k, v in os.environ.items() if not k.startswith("PLE_CASSETTE")},
        "PORT": str(port),
        "MODEL_BASE_URL": model.base_url,
        "MODEL_API_KEY": "test",
        "MODEL_NAME": "gemini-4-neon",
        "PLE_TOOLS_DIR": str(tmp_path / "ple-tools"),  # the uploaded packages, kept out of the host's /tmp
        **switched(env, check),
    }
    async with model.serving():
        proc, _ = await start_serve(env)
        try:
            result = await run_task(
                f"ws://127.0.0.1:{port}",
                instruction,
                LocalSandbox(root, mcp_servers=mcp_servers or []),
                agent_timeout_sec=agent_timeout_sec,
                mcp_servers=mcp_servers or [],
            )
        finally:
            proc.terminate()
            log = (await proc.stdout.read()).decode()
            await proc.wait()
    return result, model, log


def write(path, content):
    return chat_sse(tool_call=("write_file", {"path": str(path), "content": content}))


async def test_tool_write_to_graded_path_is_rank_checked(tmp_path):
    target = tmp_path / "work" / "output" / "r.json"
    turns = [write(target, '{"a": 1}'), write(target, "{broken"), chat_sse(text="done")]
    result, log = await run_serve(tmp_path, turns, f"Write your deliverable to `{target}`.")
    assert target.read_text() == '{"a": 1}'
    assert f"ple: not issued: {target} already holds a version that ranks higher (parses)" in log
    assert result.ended_by == "done"
    assert result.final_message.startswith("done")
    assert f"Deliverables:\n- {target}: json: object with 1 keys" in result.final_message


async def test_model_is_nudged_once_before_finishing_with_a_missing_deliverable(tmp_path):
    target = tmp_path / "work" / "output" / "r.json"
    turns = [chat_sse(text="done"), write(target, '{"a": 1}'), chat_sse(text="done now")]
    result, log = await run_serve(tmp_path, turns, f"Write your deliverable to `{target}`.", env={"PLE_OFF": "states"})
    assert log.count("ple: pre-finish audit: 1 problems") == 1
    assert target.read_text() == '{"a": 1}'
    assert result.final_message.startswith("done now")


async def test_writes_elsewhere_are_untouched(tmp_path):
    target = tmp_path / "work" / "output" / "r.json"
    scratch = tmp_path / "work" / "scratch.txt"
    turns = [write(scratch, "x"), write(target, '{"a": 1}'), chat_sse(text="done")]
    result, log = await run_serve(tmp_path, turns, f"Write your deliverable to `{target}`.")
    assert scratch.read_text() == "x"
    assert "scratch.txt" not in log
    assert result.final_message.startswith("done")


def empty_turn():
    return chat_sse(text="")


async def test_three_empty_turns_do_not_end_the_trial(tmp_path):
    target = tmp_path / "work" / "output" / "r.json"
    turns = [empty_turn() for _ in range(4)] + [write(target, '{"a": 1}'), chat_sse(text="done")]
    result, _ = await run_serve(tmp_path, turns, f"Write your deliverable to `{target}`.")
    assert target.read_text() == '{"a": 1}'
    assert result.ended_by == "done"
    assert result.final_message.startswith("done")


async def test_empty_turns_stop_at_the_limit_with_a_fallback_summary(tmp_path):
    import serve

    turns = [empty_turn() for _ in range(serve.EMPTY_TURN_LIMIT + 1)]
    result, log = await run_serve(tmp_path, turns, "Answer the question in your final message.")
    assert result.ended_by == "done"
    assert len(result.usage) == serve.EMPTY_TURN_LIMIT + 1
    assert "CassetteExhausted" not in log
    assert result.final_message == "The model gave no final summary."


async def test_nudge_names_the_tools_interface(tmp_path):
    import serve

    root = tmp_path / "work"
    root.mkdir()
    model = ScriptedModel([empty_turn(), chat_sse(text="done")])
    port = free_port()
    env = {
        **{k: v for k, v in os.environ.items() if not k.startswith("PLE_CASSETTE")},
        "PORT": str(port),
        "MODEL_BASE_URL": model.base_url,
        "MODEL_API_KEY": "test",
        "MODEL_NAME": "gemini-4-neon",
    }
    async with model.serving():
        proc, _ = await start_serve(env)
        try:
            result = await run_task(
                f"ws://127.0.0.1:{port}", "Answer the question.", LocalSandbox(root), agent_timeout_sec=300
            )
        finally:
            proc.terminate()
            await proc.wait()
    assert "tools interface" in serve.EMPTY_TURN_NUDGE
    assert model.requests[1]["messages"][-1] == {"role": "user", "content": serve.EMPTY_TURN_NUDGE}
    assert result.final_message.startswith("done")


def append(path, content):
    return chat_sse(tool_call=("write_file", {"path": str(path), "content": content, "append": True}))


async def test_rewrite_in_parts_replaces_a_graded_file_whole(tmp_path):
    target = tmp_path / "work" / "output" / "r.json"
    turns = [write(target, '{"a": 1}'), write(target, '{"v": [1, 2,'), append(target, " 3]}"), chat_sse(text="done")]
    result, _ = await run_serve(tmp_path, turns, f"Write your deliverable to `{target}`.")
    assert target.read_text() == '{"v": [1, 2, 3]}'
    assert result.final_message.startswith("done")


async def test_nudge_off_restores_the_sample_empty_turn_policy(tmp_path, monkeypatch):
    monkeypatch.setenv("PLE_OFF", "nudge")
    turns = [empty_turn() for _ in range(6)]
    result, _ = await run_serve(tmp_path, turns, "Answer the question in your final message.")
    assert result.ended_by == "done"
    assert len(result.usage) == 3


async def test_spend_cap_ends_with_a_summary_and_no_more_tool_calls(tmp_path):
    target = tmp_path / "work" / "output" / "r.json"
    turns = [
        chat_sse(tool_call=("write_file", {"path": str(target), "content": '{"a": 1}'}), usage=(100, 1_000, 0)),
        chat_sse(text="summary"),
        write(target, '{"a": 2}'),
    ]
    result, model, _ = await run_scripted(tmp_path, turns, f"Write `{target}`.", env={"TOKEN_BUDGET": "0.01"})
    assert target.read_text() == '{"a": 1}'
    assert model.requests[1]["tool_choice"] == "auto"
    assert len(model.requests) == 2
    assert result.final_message.startswith("summary")
    assert "ple: spend cap reached: $0.02 of $0.01" in result.logs


async def test_the_profile_decides_the_effort_the_model_receives(tmp_path):
    profiles = tmp_path / "profiles.json"
    profiles.write_text(json.dumps({"gemini-4-neon": {"effort_levels": {"high": "rejected: x", "medium": "ok"}}}))
    _, model, _ = await run_scripted(tmp_path, [chat_sse(text="done")], "Answer.", env={"PLE_PROFILES": str(profiles)})
    assert model.requests[0]["reasoning_effort"] == "medium"


async def test_neon_is_asked_for_no_level_so_it_runs_at_its_own(tmp_path):
    on, off = tmp_path / "on", tmp_path / "off"
    on.mkdir()
    off.mkdir()
    _, model, _ = await run_scripted(on, [chat_sse(text="done")], "Answer.")
    assert "reasoning_effort" not in model.requests[0]
    _, model, _ = await run_scripted(off, [chat_sse(text="done")], "Answer.", env={"PLE_OFF": "profile"})
    assert model.requests[0]["reasoning_effort"] == "high"


async def test_the_trial_log_ends_with_tools_and_spend(tmp_path):
    target = tmp_path / "work" / "output" / "r.json"
    turns = [write(target, '{"a": 1}'), chat_sse(text="done")]
    result, _, _ = await run_scripted(tmp_path, turns, f"Write `{target}`.")
    assert "ple: tools: write_file=1" in result.logs
    spend = [line for line in result.logs if line.startswith("ple: spend:")]
    assert spend == [
        "ple: spend: $0.00 of $10.00, 2 calls, uncached 200, cached 0, output 40, re-read 0 times (0 tokens)"
    ]


async def test_a_kept_version_is_an_event_in_the_log(tmp_path):
    target = tmp_path / "work" / "output" / "r.json"
    turns = [write(target, '{"a": 1}'), write(target, "{broken"), chat_sse(text="done")]
    result, _, _ = await run_scripted(tmp_path, turns, f"Write your deliverable to `{target}`.")
    assert f"ple: kept: {target}" in result.logs


async def test_trace_off_leaves_the_log_as_it_was(tmp_path):
    target = tmp_path / "work" / "output" / "r.json"
    turns = [write(target, '{"a": 1}'), chat_sse(text="done")]
    result, _, _ = await run_scripted(tmp_path, turns, f"Write `{target}`.", env={"PLE_OFF": "trace"})
    assert not [line for line in result.logs if line.startswith(("ple: tools", "ple: spend:"))]


async def test_an_app_action_not_done_is_named_before_the_finish(tmp_path):
    from devtools.fake_eval.mcp_stub import StubMCPServer

    task = "Work out the answer. Then post the answer in the #site-ops channel."
    with StubMCPServer() as app:
        turns = [chat_sse(text="done")] * 3
        _, model, _ = await run_scripted(tmp_path, turns, task, mcp_servers=[app.descriptor()])
    note = model.requests[1]["messages"][-1]["content"]  # the check before it finishes; the end repeats it
    assert (
        note
        == "The instruction asks you to post the answer in the #site-ops channel; no tool call that does this has succeeded yet."
    )


POST_TOOL = {"name": "post_message", "description": "Posts a message.", "inputSchema": {"type": "object"}}


class PostingApp:
    """The stub app with a post_message tool, for the hook that marks app actions done."""

    def __new__(cls):
        from devtools.fake_eval import mcp_stub

        class App(mcp_stub.StubMCPServer):
            def answer(self, message):
                if message.get("method") == "tools/list" and "id" in message:
                    tools = [mcp_stub.SECRET_WORD_TOOL, mcp_stub.RECORD_ACTION_TOOL, POST_TOOL]
                    return {"jsonrpc": "2.0", "id": message["id"], "result": {"tools": tools}}
                if (
                    message.get("method") == "tools/call"
                    and (message.get("params") or {}).get("name") == "post_message"
                ):
                    self.methods.append("tools/call")
                    text = {"type": "text", "text": "posted"}
                    return {"jsonrpc": "2.0", "id": message["id"], "result": {"content": [text], "isError": False}}
                return super().answer(message)

        return App()


async def test_a_successful_app_call_marks_its_action_done(tmp_path):
    task = "Work out the answer. Then post the answer in the #site-ops channel."
    with PostingApp() as app:
        turns = [chat_sse(tool_call=("apps__post_message", {"text": "42"})), chat_sse(text="done")]
        result, model, _ = await run_scripted(tmp_path, turns, task, mcp_servers=[app.descriptor()])
    assert len(model.requests) == 2 and result.final_message.startswith("done")
    assert "no tool call that does this has succeeded" not in str(model.requests[-1]["messages"])


async def test_actions_off_lets_an_app_task_finish_at_once(tmp_path):
    from devtools.fake_eval.mcp_stub import StubMCPServer

    task = "Work out the answer. Then post the answer in the #site-ops channel."
    with StubMCPServer() as app:
        turns = [chat_sse(text="done")]
        _, model, _ = await run_scripted(
            tmp_path, turns, task, env={"PLE_OFF": "actions"}, mcp_servers=[app.descriptor()]
        )
    assert len(model.requests) == 1
