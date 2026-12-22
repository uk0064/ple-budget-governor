"""Synthetic Chat Completions streams and cassettes for replay tests."""

import base64
import json
from pathlib import Path


def _chunk(choices: list[dict], **extra) -> bytes:
    chunk = {
        "id": "chatcmpl-test",
        "object": "chat.completion.chunk",
        "created": 0,
        "model": "test-model",
        "choices": choices,
        **extra,
    }
    return b"data: " + json.dumps(chunk).encode() + b"\n\n"


def chat_sse(
    *,
    tool_call: tuple[str, dict | str] | None = None,
    text: str | None = None,
    usage: tuple[int, int, int] = (100, 20, 0),
    say: str | None = None,
) -> bytes:
    """Returns one streamed model turn: either a single tool call or a text answer, then its usage.

    `say` is a line of text the model puts beside its tool call. Arguments given as a string are sent as
    they are, so a test can script arguments that are not valid JSON."""
    if (tool_call is None) == (text is None):
        raise ValueError("give exactly one of tool_call and text")
    if say is not None and tool_call is None:
        raise ValueError("say goes beside a tool call")
    opening = {"role": "assistant"} | ({"content": say} if say else {})
    parts = [_chunk([{"index": 0, "delta": opening, "finish_reason": None}])]
    if tool_call is not None:
        name, args = tool_call
        call = {
            "index": 0,
            "id": "call_1",
            "type": "function",
            "function": {"name": name, "arguments": args if isinstance(args, str) else json.dumps(args)},
        }
        parts.append(_chunk([{"index": 0, "delta": {"tool_calls": [call]}, "finish_reason": "tool_calls"}]))
    else:
        parts.append(_chunk([{"index": 0, "delta": {"content": text}, "finish_reason": "stop"}]))
    prompt, completion, cached = usage
    parts.append(
        _chunk(
            [],
            usage={
                "prompt_tokens": prompt,
                "completion_tokens": completion,
                "total_tokens": prompt + completion,
                "prompt_tokens_details": {"cached_tokens": cached},
            },
        )
    )
    parts.append(b"data: [DONE]\n\n")
    return b"".join(parts)


def chat_calls(calls: list[tuple[str, dict]], usage: tuple[int, int, int] = (100, 20, 0)) -> bytes:
    """Returns one streamed model turn holding several tool calls, in order, then its usage."""
    parts = [_chunk([{"index": 0, "delta": {"role": "assistant"}, "finish_reason": None}])]
    for k, (name, args) in enumerate(calls):
        call = {
            "index": k,
            "id": f"call_{k + 1}",
            "type": "function",
            "function": {"name": name, "arguments": json.dumps(args)},
        }
        parts.append(_chunk([{"index": 0, "delta": {"tool_calls": [call]}, "finish_reason": None}]))
    parts.append(_chunk([{"index": 0, "delta": {}, "finish_reason": "tool_calls"}]))
    prompt, completion, cached = usage
    usage_part = {"prompt_tokens": prompt, "completion_tokens": completion, "total_tokens": prompt + completion}
    parts.append(_chunk([], usage=usage_part | {"prompt_tokens_details": {"cached_tokens": cached}}))
    parts.append(b"data: [DONE]\n\n")
    return b"".join(parts)


def write_cassette(path: Path, bodies: list[bytes]) -> None:
    """Writes a cassette of streamed responses with no request digests, so lenient replay serves them in order."""
    with Path(path).open("w", encoding="utf-8") as f:
        for seq, body in enumerate(bodies):
            line = {
                "seq": seq,
                "method": "POST",
                "path": "/v1/chat/completions",
                "request_sha256": "",
                "status": 200,
                "content_type": "text/event-stream",
                "body_b64": base64.b64encode(body).decode("ascii"),
            }
            f.write(json.dumps(line) + "\n")
