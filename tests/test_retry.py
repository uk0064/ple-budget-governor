import openai
import pytest

import serve
from ple import retry
from ple.retry import Waits, is_capacity
from tests.model_server import ScriptedModel
from tests.sse import chat_sse


class Status(Exception):
    def __init__(self, code):
        super().__init__(f"HTTP {code}")
        self.status_code = code


def test_capacity_errors_wait_past_the_sample_schedule(monkeypatch):
    monkeypatch.setattr(retry, "PATIENCE_SEC", 400)
    monkeypatch.setattr(retry, "JITTER_SEC", 0)
    w = Waits((5, 15))
    assert [w.after(Status(429)) for _ in range(6)] == [5, 15, 120, 120, 120, None]


def test_other_errors_keep_the_sample_schedule():
    w = Waits((5, 15))
    assert [w.after(Status(500)) for _ in range(3)] == [5, 15, None]


def test_not_patient_is_the_sample_schedule():
    w = Waits((5, 15), patient=False)
    assert [w.after(Status(429)) for _ in range(3)] == [5, 15, None]


def test_capacity_is_recognised_in_stream_messages():
    assert is_capacity(Exception("the stream reported an error: RESOURCE_EXHAUSTED"))
    assert not is_capacity(Exception("the stream reported an error: invalid argument"))


TOO_MANY = (429, b'{"error": {"message": "Resource exhausted", "code": 429}}')


class StubSession:
    def __init__(self, time_left):
        self._left = time_left
        self.final_message = ""
        self.logs = []

    def time_left(self):
        return self._left

    async def log(self, text):
        self.logs.append(text)

    async def usage(self, *args):
        pass


def agent_for(model, monkeypatch, *, time_left):
    monkeypatch.setattr(serve, "client", openai.AsyncOpenAI(base_url=model.base_url, api_key="x", max_retries=0))
    monkeypatch.setattr(serve, "RETRY_WAITS", (0,))
    monkeypatch.setattr(retry, "LONG_WAIT_SEC", retry.LONG_WAIT_SEC if time_left else 0)
    monkeypatch.setattr(retry, "JITTER_SEC", 0)
    agent = serve.Agent(StubSession(time_left))
    agent.messages = [{"role": "user", "content": "hi"}]
    agent.finish_margin = 180
    return agent


async def test_a_long_429_storm_is_waited_out(monkeypatch):
    model = ScriptedModel([TOO_MANY, TOO_MANY, TOO_MANY, chat_sse(text="ok")])
    async with model.serving():
        reply = await agent_for(model, monkeypatch, time_left=None).complete()
    assert reply.text == "ok"
    assert len(model.requests) == 4


async def test_retry_off_gives_up_after_the_sample_schedule(monkeypatch):
    monkeypatch.setenv("PLE_OFF", "retry")
    model = ScriptedModel([TOO_MANY, TOO_MANY, chat_sse(text="ok")])
    async with model.serving():
        with pytest.raises(openai.RateLimitError):
            await agent_for(model, monkeypatch, time_left=None).complete()


async def test_patience_never_waits_past_the_time_reserve(monkeypatch):
    model = ScriptedModel([TOO_MANY, TOO_MANY, chat_sse(text="ok")])
    async with model.serving():
        with pytest.raises(serve.OutOfTime):
            await agent_for(model, monkeypatch, time_left=200).complete()
    assert len(model.requests) == 2
