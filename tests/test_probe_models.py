import json

import openai

from devtools.probe_models import probe_effort, probe_model, write_profiles
from tests.model_server import ScriptedModel

OK_JSON = (
    200,
    json.dumps(
        {
            "id": "c1",
            "object": "chat.completion",
            "created": 0,
            "model": "m",
            "choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": "ok"}}],
            "usage": {"prompt_tokens": 10, "completion_tokens": 1, "total_tokens": 11},
        }
    ).encode(),
)
TOO_MANY = (429, b'{"error": {"message": "Resource exhausted", "code": 429}}')


def client_for(model):
    return openai.AsyncOpenAI(base_url=model.base_url, api_key="x", max_retries=0, timeout=120)


async def test_effort_levels_classify_ok_rejected_and_unknown():
    turns = [OK_JSON, (400, b'{"error": {"message": "reasoning_effort xhigh is not supported"}}'), TOO_MANY]
    async with ScriptedModel(turns).serving() as model:
        levels = await probe_effort(client_for(model), "m", ("low", "xhigh", "max"))
    assert levels == {"low": "ok", "xhigh": "rejected: reasoning_effort xhigh is not supported", "max": "unknown: 429"}


async def test_capacity_never_marks_a_feature_unsupported():
    async with ScriptedModel([TOO_MANY] * 40).serving() as model:
        profile = await probe_model(client_for(model), model.base_url, "m")
    assert profile["image_input"] is None and profile["tool_round_trip"] is None
    assert all(v.startswith("unknown") for v in profile["effort_levels"].values())


def test_probe_merges_into_existing_profiles(tmp_path):
    out = tmp_path / "profiles.json"
    out.write_text(json.dumps({"other": {"token_limit_param": "max_tokens"}}))
    write_profiles(out, {"m": {"token_limit_param": "max_completion_tokens"}})
    assert set(json.loads(out.read_text())) == {"other", "m"}


def completion(message, cached=0):
    usage = {"prompt_tokens": 10, "completion_tokens": 1, "total_tokens": 11}
    usage["prompt_tokens_details"] = {"cached_tokens": cached}
    body = {"id": "c", "object": "chat.completion", "created": 0, "model": "m", "usage": usage}
    body["choices"] = [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", **message}}]
    return (200, json.dumps(body).encode())


def calls(*labels):
    return [
        {
            "id": f"t{n}",
            "type": "function",
            "function": {"name": "get_number", "arguments": json.dumps({"label": label})},
            "provider_specific_fields": {"thought_signature": "sig"},
        }
        for n, label in enumerate(labels)
    ]


async def test_a_model_that_accepts_everything_gets_a_full_profile():
    info = {"data": [{"model_name": "m", "model_info": {"max_output_tokens": 8192, "max_input_tokens": 131072}}]}
    turns = [
        (200, json.dumps(info).encode()),
        completion({"content": None, "tool_calls": calls("a")}),
        completion({"content": "42"}),
        completion({"content": None, "tool_calls": calls("a", "b")}),
        *[completion({"content": "ok"})] * 8,
        completion({"content": "ok"}, cached=4000),
    ]
    async with ScriptedModel(turns).serving() as model:
        profile = await probe_model(client_for(model), model.base_url, "m")
    assert model.paths[0] == "/model/info"
    assert (profile["max_output_tokens"], profile["context_window"]) == (8192, 131072)
    assert profile["tool_round_trip"] is True and profile["parallel_tool_calls"] == 2
    assert profile["tool_extras"] == ["tool_calls[].provider_specific_fields"]
    assert set(profile["effort_levels"].values()) == {"ok"}
    assert profile["token_limit_param"] == "max_completion_tokens"
    assert profile["image_input"] is True and profile["cache_in_usage"] is True


def test_a_new_probe_keeps_the_documented_rules(tmp_path):
    import json

    out = tmp_path / "profiles.json"
    documented = {"rejects": ["thinking_budget"], "note": "documented", "unset_effort": "xhigh"}
    out.write_text(json.dumps({"m": {**documented, "image_input": None}}))
    write_profiles(out, {"m": {"image_input": True}})
    assert json.loads(out.read_text())["m"] == {**documented, "image_input": True}
