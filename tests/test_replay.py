"""Record and replay of model calls at the HTTP layer."""

import itertools
import json

import httpx2
import openai
import pytest

from ple.replay import CassetteExhausted, CassetteTransport, ReplayMismatch, http_client_from_env, request_digest

URL = "http://model.invalid/v1/chat/completions"
HEADERS = {"Authorization": "Bearer sk-secret", "Content-Type": "application/json"}


def counting_inner() -> httpx2.MockTransport:
    counter = itertools.count(1)

    def handler(request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(200, json={"n": next(counter), "echo": json.loads(request.content)})

    return httpx2.MockTransport(handler)


async def post(transport, body: dict) -> httpx2.Response:
    async with openai.DefaultAsyncHttpx2Client(transport=transport) as client:
        return await client.post(URL, headers=HEADERS, content=json.dumps(body))


async def record(path, bodies):
    transport = CassetteTransport(path, "record", inner=counting_inner())
    return [await post(transport, body) for body in bodies]


async def test_record_then_replay_returns_same_bodies(tmp_path):
    cassette = tmp_path / "c.jsonl"
    recorded = await record(cassette, [{"q": 1}, {"q": 2}])
    replay = CassetteTransport(cassette, "replay")
    replayed = [await post(replay, {"q": 1}), await post(replay, {"q": 2})]
    assert [(r.status_code, r.content) for r in replayed] == [(r.status_code, r.content) for r in recorded]
    assert replay.divergences == 0


async def test_cassette_never_stores_headers_or_key(tmp_path):
    await record(tmp_path / "c.jsonl", [{"q": 1}, {"q": 2}])
    text = (tmp_path / "c.jsonl").read_text()
    assert "sk-secret" not in text and "authorization" not in text.lower()


async def test_strict_replay_raises_on_different_request(tmp_path):
    await record(tmp_path / "c.jsonl", [{"q": 1}])
    with pytest.raises(ReplayMismatch):
        await post(CassetteTransport(tmp_path / "c.jsonl", "replay", strict=True), {"q": "other"})


async def test_lenient_replay_counts_divergence(tmp_path):
    recorded = await record(tmp_path / "c.jsonl", [{"q": 1}])
    transport = CassetteTransport(tmp_path / "c.jsonl", "replay")
    response = await post(transport, {"q": "other"})
    assert response.content == recorded[0].content
    assert transport.divergences == 1


async def test_replay_past_end_raises(tmp_path):
    await record(tmp_path / "c.jsonl", [{"q": 1}])
    transport = CassetteTransport(tmp_path / "c.jsonl", "replay")
    await post(transport, {"q": 1})
    with pytest.raises(CassetteExhausted):
        await post(transport, {"q": 1})


def test_request_digest_ignores_json_key_order():
    a = httpx2.Request("POST", URL, content=b'{"a": 1, "b": [1, 2]}')
    b = httpx2.Request("POST", URL, content=b'{"b":[1,2],"a":1}')
    c = httpx2.Request("POST", URL, content=b'{"b":[2,1],"a":1}')
    assert request_digest(a) == request_digest(b) != request_digest(c)


def test_env_helper():
    assert http_client_from_env({}) is None
    with pytest.raises(ValueError):
        http_client_from_env({"PLE_CASSETTE": "c.jsonl", "PLE_CASSETTE_MODE": "bogus"})
    assert isinstance(
        http_client_from_env({"PLE_CASSETTE": "c.jsonl", "PLE_CASSETTE_MODE": "replay"}), httpx2.AsyncClient
    )


async def test_lenient_divergence_is_reported_on_stderr(tmp_path, capsys):
    await record(tmp_path / "c.jsonl", [{"q": 1}])
    await post(CassetteTransport(tmp_path / "c.jsonl", "replay"), {"q": "other"})
    assert "ple.replay: divergence" in capsys.readouterr().err
