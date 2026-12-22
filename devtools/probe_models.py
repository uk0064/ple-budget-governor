"""Measures what each model accepts through the model proxy and writes the capability profiles.

Usage:
    MODEL_PROXY_KEY=... uv run python -m devtools.probe_models --base-url http://127.0.0.1:4000/v1 \
        --models gemini-4-neon,gemini-3.8-flash --out ple/profiles.json
    ... --models gemini-4-neon --watch 10 --rounds 12   # availability only, one call per model per round

Every request is made once and classified on its own: a 400 or 422 means the model rejects what was asked,
while a capacity error, a server error or a timeout leaves the answer unknown. Nothing is marked unsupported
on an unknown.
"""

import argparse
import asyncio
import base64
import json
import os
import re
import urllib.error
import urllib.request
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import openai

EFFORT_LEVELS = ("low", "medium", "high", "xhigh", "max")
THINKING_LEVELS = ("low", "medium", "high")
SMALL_OUTPUT = 512
# message fields every Chat Completions client already sends back; anything else is a provider extra
_STANDARD_FIELDS = {"role", "content", "tool_calls", "refusal", "function_call", "audio", "annotations"}
_STANDARD_CALL_FIELDS = {"id", "type", "function", "index"}
# a 1x1 white PNG
_PIXEL = base64.b64encode(
    bytes.fromhex(
        "89504e470d0a1a0a0000000d4948445200000001000000010806000000"
        "1f15c4890000000d49444154789c63f8ffffff7f0009fb03fd2a86e38a0000000049454e44ae426082"
    )
).decode()
_NUMBER_TOOL = {
    "type": "function",
    "function": {
        "name": "get_number",
        "description": "Returns the number stored under a label.",
        "parameters": {"type": "object", "properties": {"label": {"type": "string"}}, "required": ["label"]},
    },
}
_CAPACITY = re.compile(r"\b(429|503)\b|RESOURCE_EXHAUSTED|overloaded|rate.?limit", re.IGNORECASE)


def classify(status: int | None, body: str) -> str:
    """ "ok", "rejected: <reason>" for a 400 or 422, else "unknown: <status or error>"."""
    if status is not None and 200 <= status < 300:
        return "ok"
    if status in (400, 422):
        return f"rejected: {_reason(body)}"
    return f"unknown: {status if status is not None else _reason(body)}"


def _reason(body: str) -> str:
    try:
        data = json.loads(body)
    except ValueError:
        return body.strip()[:200]
    error = data.get("error", data) if isinstance(data, dict) else data
    message = error.get("message") if isinstance(error, dict) else error
    return str(message if message is not None else body).strip()[:200]


async def _chat(client: openai.AsyncOpenAI, model: str, **kwargs) -> tuple[str, Any]:
    """One non-streaming call: its classification, and the completion when it succeeded."""
    if "max_tokens" not in kwargs:
        kwargs.setdefault("max_completion_tokens", SMALL_OUTPUT)
    try:
        completion = await client.chat.completions.create(model=model, **kwargs)
    except openai.APIStatusError as exc:
        return classify(exc.status_code, exc.response.text), None
    except openai.APIError as exc:
        return classify(None, f"{type(exc).__name__}: {exc}"), None
    return "ok", completion


def _ask(text: str) -> list[dict]:
    return [{"role": "user", "content": text}]


async def probe_effort(client: openai.AsyncOpenAI, model: str, levels: Sequence[str]) -> dict[str, str]:
    """Whether each reasoning effort level is accepted."""
    result = {}
    for level in levels:
        result[level], _ = await _chat(client, model, messages=_ask("Reply with the word ok."), reasoning_effort=level)
    return result


async def probe_token_limit(client: openai.AsyncOpenAI, model: str) -> str | None:
    """The token-limit parameter the model accepts; None when neither answer is known to be accepted."""
    verdict, _ = await _chat(client, model, messages=_ask("Reply with the word ok."))
    if verdict == "ok":
        return "max_completion_tokens"
    if verdict.startswith("rejected"):
        verdict, _ = await _chat(client, model, messages=_ask("Reply with the word ok."), max_tokens=SMALL_OUTPUT)
        if verdict == "ok":
            return "max_tokens"
    return None


def _root(base_url: str) -> str:
    return re.sub(r"/v1/?$", "", base_url.rstrip("/"))


def _http(url: str, key: str, payload: dict | None = None) -> tuple[int | None, str]:
    """A plain request outside the OpenAI client, for the proxy's own routes."""
    data = json.dumps(payload).encode() if payload is not None else None
    headers = {"Authorization": f"Bearer {key}", "x-goog-api-key": key, "Content-Type": "application/json"}
    request = urllib.request.Request(url, data=data, headers=headers, method="POST" if data else "GET")
    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            return response.status, response.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode("utf-8", "replace")
    except (OSError, ValueError) as exc:
        return None, f"{type(exc).__name__}: {exc}"


async def probe_limits(base_url: str, key: str, model: str) -> tuple[int | None, int | None]:
    """(max output tokens, context window) from the proxy's model info; None for what it does not say."""
    status, body = await asyncio.to_thread(_http, f"{_root(base_url)}/model/info", key)
    if status != 200:
        return None, None
    try:
        entries = json.loads(body).get("data") or []
    except (ValueError, AttributeError):
        return None, None
    for entry in entries:
        if entry.get("model_name") == model:
            info = entry.get("model_info") or {}
            return info.get("max_output_tokens"), info.get("max_input_tokens")
    return None, None


async def probe_image(client: openai.AsyncOpenAI, model: str) -> bool | None:
    content = [
        {"type": "text", "text": "What colour is this image? One word."},
        {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{_PIXEL}"}},
    ]
    verdict, _ = await _chat(client, model, messages=[{"role": "user", "content": content}])
    return _known(verdict)


def _known(verdict: str) -> bool | None:
    return True if verdict == "ok" else False if verdict.startswith("rejected") else None


async def probe_cache(client: openai.AsyncOpenAI, model: str) -> bool | None:
    """Whether a repeated prefix of about 4,000 tokens shows cached tokens in the second call's usage."""
    prefix = " ".join(f"Rule {i}: the gauge reads in kilopascals and logs every {i} minutes." for i in range(300))
    messages = [{"role": "system", "content": prefix}, *_ask("Reply with the word ok.")]
    completion = None
    for _ in range(2):
        verdict, completion = await _chat(client, model, messages=messages)
        if verdict != "ok":
            return None
    details = getattr(completion.usage, "prompt_tokens_details", None)
    return bool(getattr(details, "cached_tokens", 0))


def _extras(message: dict) -> list[str]:
    found = {key for key in message if key not in _STANDARD_FIELDS}
    for call in message.get("tool_calls") or []:
        found |= {f"tool_calls[].{key}" for key in call if key not in _STANDARD_CALL_FIELDS}
        found |= {
            f"tool_calls[].function.{key}" for key in call.get("function") or {} if key not in ("name", "arguments")
        }
    return sorted(found)


async def probe_tools(client: openai.AsyncOpenAI, model: str) -> tuple[bool | None, list[str], int | None]:
    """(tool round trip works, extra fields a tool-call turn carries, calls made when two are asked for)."""
    ask = _ask("Use get_number for the label 'a', then reply with the number.")
    verdict, completion = await _chat(client, model, messages=ask, tools=[_NUMBER_TOOL])
    round_trip, extras = None, []
    message = completion.choices[0].message.model_dump(exclude_none=True) if completion else {}
    if verdict.startswith("rejected"):
        round_trip = False
    elif message.get("tool_calls"):
        extras = _extras(message)
        results = [{"role": "tool", "tool_call_id": c["id"], "content": "42"} for c in message["tool_calls"]]
        verdict, _ = await _chat(client, model, messages=[*ask, message, *results], tools=[_NUMBER_TOOL])
        round_trip = _known(verdict)
    both = _ask("Use get_number twice in this one turn, for the labels 'a' and 'b', before answering.")
    verdict, completion = await _chat(client, model, messages=both, tools=[_NUMBER_TOOL])
    parallel = len(completion.choices[0].message.tool_calls or []) if completion else None
    return round_trip, extras, parallel


async def probe_native(base_url: str, key: str, model: str) -> dict[str, str]:
    """Whether each Gemini thinking level is accepted on the native generateContent route."""
    levels = {}
    for level in THINKING_LEVELS:
        payload = {
            "contents": [{"role": "user", "parts": [{"text": "Reply with the word ok."}]}],
            "generationConfig": {"maxOutputTokens": SMALL_OUTPUT, "thinkingConfig": {"thinkingLevel": level}},
        }
        url = f"{_root(base_url)}/v1beta/models/{model}:generateContent"
        status, body = await asyncio.to_thread(_http, url, key, payload)
        levels[level] = classify(status, body)
    return levels


async def probe_model(client: openai.AsyncOpenAI, base_url: str, model: str) -> dict:
    """One model's whole capability profile."""
    max_output, window = await probe_limits(base_url, client.api_key, model)
    round_trip, extras, parallel = await probe_tools(client, model)
    profile = {
        "probed_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "effort_levels": await probe_effort(client, model, EFFORT_LEVELS),
        "token_limit_param": await probe_token_limit(client, model),
        "max_output_tokens": max_output,
        "context_window": window,
        "image_input": await probe_image(client, model),
        "cache_in_usage": await probe_cache(client, model),
        "tool_round_trip": round_trip,
        "tool_extras": extras,
        "parallel_tool_calls": parallel,
    }
    if "gemini" in model.lower():
        profile["native"] = {"thinking_levels": await probe_native(base_url, client.api_key, model)}
    return profile


async def watch(client: openai.AsyncOpenAI, models: Sequence[str], minutes: float, rounds: int) -> dict[str, dict]:
    """One basic call per model per round; counts calls that succeeded, met a capacity error, or failed otherwise."""
    counts = {model: {"ok": 0, "capacity": 0, "other": 0} for model in models}
    for n in range(rounds):
        for model in models:
            verdict, _ = await _chat(client, model, messages=_ask("Reply with the word ok."))
            kind = "ok" if verdict == "ok" else "capacity" if _CAPACITY.search(verdict) else "other"
            counts[model][kind] += 1
            print(f"round {n + 1}/{rounds} {model}: {verdict}", flush=True)
        if n + 1 < rounds:
            await asyncio.sleep(minutes * 60)
    return counts


def write_profiles(path: Path, profiles: dict[str, dict]) -> None:
    """Merges `profiles` into the file at `path`, keeping the models it does not mention and what is documented
    for those it does (`rejects`, `unset_effort`, `note`): a probe measures, it does not know what the model
    refuses, nor the effort it runs at when none is asked for."""
    existing = json.loads(path.read_text()) if path.exists() else {}
    for model, profile in profiles.items():
        kept = {k: v for k, v in existing.get(model, {}).items() if k in ("rejects", "unset_effort", "note")}
        existing[model] = {**kept, **profile}
    path.write_text(json.dumps(existing, indent=2, sort_keys=True) + "\n")


async def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Measure what each model accepts through the model proxy.")
    parser.add_argument("--base-url", required=True, help="the proxy's OpenAI-compatible URL, ending in /v1")
    parser.add_argument("--models", required=True, help="comma-separated model names as the proxy knows them")
    parser.add_argument("--out", type=Path, default=Path("ple/profiles.json"))
    parser.add_argument("--watch", type=float, help="minutes between availability rounds; probes nothing else")
    parser.add_argument("--rounds", type=int, default=12)
    args = parser.parse_args(argv)
    key = os.environ.get("MODEL_PROXY_KEY") or "none"
    client = openai.AsyncOpenAI(base_url=args.base_url, api_key=key, max_retries=0, timeout=300)
    models = [m.strip() for m in args.models.split(",") if m.strip()]
    if args.watch is not None:
        counts = await watch(client, models, args.watch, args.rounds)
        current = json.loads(args.out.read_text()) if args.out.exists() else {}
        write_profiles(args.out, {m: {**current.get(m, {}), "availability": c} for m, c in counts.items()})
        return
    for model in models:
        profile = await probe_model(client, args.base_url, model)
        write_profiles(args.out, {model: profile})
        print(json.dumps({model: profile}, indent=2), flush=True)


if __name__ == "__main__":
    asyncio.run(main())
