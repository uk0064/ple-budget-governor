"""run_task: the evaluator's side of the serve protocol, against stub harnesses."""

import asyncio

from devtools.fake_eval.sandbox import LocalSandbox
from devtools.fake_eval.session import run_task
from tests.helpers import stub_harness


async def test_done_with_deliverable(tmp_path):
    async def h(s):
        await s.write_file("out/a.txt", b"hi")
        await s.usage("gemini-4-neon", 10, 5, 0)
        return "wrote out/a.txt"

    async with stub_harness(h) as url:
        r = await run_task(url, "task", LocalSandbox(tmp_path), agent_timeout_sec=60, transcript=tmp_path / "t.jsonl")
    assert (r.ended_by, r.final_message, r.cancelled) == ("done", "wrote out/a.txt", False)
    assert (tmp_path / "out/a.txt").read_bytes() == b"hi" and r.usage[0]["output_tokens"] == 5
    assert "aGk=" not in (tmp_path / "t.jsonl").read_text()  # payloads are hashed, not stored


async def test_at_most_eight_in_flight(tmp_path):
    async def h(s):
        await asyncio.gather(*(s.exec("sleep 0.5") for _ in range(12)))
        return "ok"

    async with stub_harness(h) as url:
        r = await run_task(url, "t", LocalSandbox(tmp_path), agent_timeout_sec=60)
    assert r.peak_in_flight == 8 and r.requests == 12


async def test_timeout_sends_cancel_and_accepts_late_done(tmp_path):
    async def h(s):
        s.final_message = "partial"
        await asyncio.sleep(3600)

    async with stub_harness(h) as url:
        r = await run_task(url, "t", LocalSandbox(tmp_path), agent_timeout_sec=1, cancel_grace_sec=10)
    assert (r.ended_by, r.cancelled, r.final_message) == ("done", True, "partial")


async def test_more_than_20_malformed_frames_end_the_task(tmp_path):
    async def h(s):
        for i in range(21):
            await s.send({"type": "bogus", "id": str(i)})
        await asyncio.sleep(3600)

    async with stub_harness(h) as url:
        r = await run_task(url, "t", LocalSandbox(tmp_path), agent_timeout_sec=60)
    assert (r.ended_by, r.malformed) == ("malformed", 21)


async def test_socket_closed_without_done(tmp_path):
    async def h(s):
        await s.ws.close()
        await asyncio.sleep(3600)

    async with stub_harness(h) as url:
        r = await asyncio.wait_for(run_task(url, "t", LocalSandbox(tmp_path), agent_timeout_sec=60), 10)
    assert r.ended_by == "closed"
