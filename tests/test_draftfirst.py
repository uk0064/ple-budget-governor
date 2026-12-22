"""No compaction before the first version (`draftfirst`): the reading stays whole until a draft is written from it,
up to a ceiling on the prompt; and every compaction is logged with the share of budget it came at."""

import json

from tests.sse import chat_sse
from tests.test_e2e_guard import run_scripted, write

ROOMY = {"TOKEN_BUDGET": "100.00", "COMPACT_AT_TOKENS": "2000"}


def bash(tokens):
    return chat_sse(tool_call=("bash", {"command": "true"}), usage=(tokens, 0, 0))


def is_notes_call(request) -> bool:
    last = request["messages"][-1]
    return last["role"] == "user" and "The conversation is getting long" in str(last["content"])


def first_index(model, test) -> int | None:
    return next((i for i, r in enumerate(model.requests) if test(r)), None)


def wrote(request) -> bool:
    last = request["messages"][-1]
    return last["role"] == "tool" and "output/r.json" in str(last["content"])


async def run(tmp_path, tokens, off="", notes_first=False):
    """Twelve short turns, then one over the compaction point; the draft is written on the next turn, unless
    `notes_first` scripts the notes reply there (for a compaction that does not wait)."""
    target = tmp_path / "work" / "output" / "r.json"
    turns = [bash(100) for _ in range(12)] + [bash(tokens)]
    if notes_first:
        turns += [chat_sse(text="QX notes"), write(target, '{"a": 1}'), bash(tokens), chat_sse(text="done")]
    else:
        turns += [write(target, '{"a": 1}'), bash(tokens), chat_sse(text="QX notes"), chat_sse(text="done")]
    env = {**ROOMY, "PLE_OFF": off} if off else ROOMY
    result, model, _ = await run_scripted(tmp_path, turns, f"Write `{target}`.", env=env)
    notes_at = first_index(model, is_notes_call)
    written_at = first_index(model, wrote)
    return result, notes_at, written_at


async def test_compaction_waits_for_the_first_version(tmp_path):
    result, notes_at, written_at = await run(tmp_path, 3_000)
    assert written_at is not None and notes_at is not None and notes_at > written_at
    assert "ple: compaction: deferred until the first version" in result.logs


async def test_compaction_runs_once_a_first_version_exists(tmp_path):
    result, notes_at, written_at = await run(tmp_path, 3_000)
    assert notes_at == written_at + 1  # the call after the version is seen
    assert any(line.startswith("ple: compaction: at ") and line.endswith("first version: yes") for line in result.logs)


async def test_compaction_runs_past_the_ceiling_without_a_first_version(tmp_path):
    result, notes_at, written_at = await run(tmp_path, 4_000, notes_first=True)
    assert notes_at is not None and written_at is not None and notes_at < written_at
    assert "ple: compaction: deferred until the first version" not in result.logs


async def test_compaction_is_logged_with_its_share(tmp_path):
    result, notes_at, _ = await run(tmp_path, 3_000, off="draftfirst", notes_first=True)
    assert notes_at is not None
    assert any(line == "ple: compaction: at 0%, first version: no" for line in result.logs)


async def test_a_known_window_caps_the_wait(tmp_path):
    profiles = tmp_path / "profiles.json"
    limits = {"effort_levels": {}, "token_limit_param": None, "max_output_tokens": 1000, "context_window": 4000}
    profiles.write_text(json.dumps({"gemini-4-neon": limits}))
    target = tmp_path / "work" / "output" / "r.json"
    turns = [bash(100) for _ in range(12)] + [bash(2_500)]  # over the point, under 1.6 times it, past the room
    turns += [chat_sse(text="QX notes"), write(target, '{"a": 1}'), chat_sse(text="done")]
    env = {**ROOMY, "PLE_PROFILES": str(profiles)}
    result, model, _ = await run_scripted(tmp_path, turns, f"Write `{target}`.", env=env)
    assert "ple: compaction: deferred until the first version" not in result.logs
    assert first_index(model, is_notes_call) is not None
