"""Requirements read again from their cited text in a clean side call."""

from ple import domain, kb, orchestrator, reextract, sidecall
from tests.test_domain import FakeSession, project, start
from tests.test_subagent import Spend

CITED = "Section 2.3: the feeder voltage drop shall not exceed 5 % at full load."


class Reply:
    def __init__(self, text):
        self.text, self.usage, self.calls = text, None, {}


async def recorded(tmp_path, monkeypatch, answer):
    session = await start(FakeSession(project(tmp_path)))
    req = {"id": "R1", "text": "feeder voltage drop", "limit": "<= 3 %", "source": "specs/Pump_Spec_RevB.txt 2.3"}
    await domain.call(session, "requirement", req)
    monkeypatch.setattr(kb, "source_texts", lambda s, source: [("specs/Pump_Spec_RevB.txt", CITED)])
    asked = []

    async def stream(messages, choice, reserve, head):
        asked.append(messages)
        return Reply(answer)

    sidecall.bind(session, stream, None, Spend(), lambda: 60.0)
    return session, asked


async def test_a_requirement_read_differently_in_a_clean_pass_is_reported(tmp_path, monkeypatch):
    answer = '{"limit": "<= 5 %", "quote": "the feeder voltage drop shall not exceed 5 % at full load"}'
    session, asked = await recorded(tmp_path, monkeypatch, answer)
    note = await reextract.run(session)
    assert note.startswith("A clean reading of specs/Pump_Spec_RevB.txt gives R1 `<= 5 %`")
    assert "but R1 records `<= 3 %`" in note
    (messages,) = asked
    assert [m["role"] for m in messages] == ["system", "user"]
    assert CITED in messages[1]["content"] and "feeder voltage drop" in messages[1]["content"]


async def test_a_matching_reading_says_nothing(tmp_path, monkeypatch):
    session, asked = await recorded(tmp_path, monkeypatch, 'Here: {"limit": "<= 3 %", "quote": "3 %"}')
    assert await reextract.run(session) == "" and len(asked) == 1


async def test_reextract_off_makes_no_side_call(tmp_path, monkeypatch):
    session, asked = await recorded(tmp_path, monkeypatch, '{"limit": "<= 5 %", "quote": "x"}')
    monkeypatch.setenv("PLE_OFF", "reextract")
    assert await reextract.run(session) == "" and asked == []


async def test_the_check_brief_carries_the_clean_reading_once(tmp_path, monkeypatch):
    from tests.test_orchestrator import Spend as Used
    from tests.test_orchestrator import run

    notes = []

    async def solve(session):
        req = {"id": "R1", "text": "feeder voltage drop", "limit": "<= 3 %", "source": "specs/QX_Spec.txt 2.3"}
        await domain.call(session, "requirement", req)
        monkeypatch.setattr(kb, "source_texts", lambda s, source: [("specs/QX_Spec.txt", CITED)])

        async def stream(messages, choice, reserve, head):
            return Reply('{"limit": "<= 5 %", "quote": "shall not exceed 5 %"}')

        sidecall.bind(session, stream, None, Spend(), lambda: 60.0)
        for used in (0.30, 0.72, 0.74, 0.86):  # first version, check, check, issue
            notes.append(await orchestrator.before_call(session, Used(spent_usd=used)) or "")

    await run(tmp_path, solve, "Report the feeder voltage drop in your final message.")
    assert sum("A clean reading of specs/QX_Spec.txt gives R1" in n for n in notes) == 1


async def many(tmp_path, monkeypatch, n):
    session, asked = await recorded(tmp_path, monkeypatch, '{"limit": "<= 3 %", "quote": "3 %"}')
    for i in range(2, n + 1):
        req = {"id": f"R{i}", "text": f"feeder {i} drop", "limit": "<= 3 %", "source": "specs/Pump_Spec_RevB.txt 2.3"}
        await domain.call(session, "requirement", req)
    await reextract.run(session)
    return asked


async def test_every_confirmed_hard_requirement_is_reread(tmp_path, monkeypatch):
    assert len(await many(tmp_path, monkeypatch, 8)) == 8


async def test_reextractall_off_keeps_the_old_cap(tmp_path, monkeypatch):
    monkeypatch.setenv("PLE_OFF", "reextractall")
    assert len(await many(tmp_path, monkeypatch, 8)) == reextract.MOST
