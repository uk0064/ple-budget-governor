"""Requirement sentences in basis-of-design text, and which of them nothing answers."""

from ple.basis import Sentence, quantities, requirement_sentences, unanswered

TEXT = """2.1 General. The contractor shall coordinate all trades.
2.2 Feeder voltage drop shall not exceed 2 % and total drop shall not exceed 5%.
Branch circuits are sized for convenience. Lobby lighting: minimum 200 lux at floor level.
Note: see sheet E-401 for 3 additional details.
The design wind speed is 115 mph."""


def test_requirement_sentences():
    found = requirement_sentences(TEXT)
    assert [s.text for s in found] == [
        "2.2 Feeder voltage drop shall not exceed 2 % and total drop shall not exceed 5%.",
        "Lobby lighting: minimum 200 lux at floor level.",
    ]
    assert [str(q) for q in found[0].quantities] == ["2 %", "5 %"]


def test_quantities_need_a_unit():
    assert [str(q) for q in quantities("between 3 and 4 floors, 12 ft clear, 1,200 sq ft, R-30, 2.5 in.")] == [
        "12 ft",
        "1200 sq ft",
        "2.5 in",
    ]


def test_recorded_or_delivered_numbers_are_not_listed():
    sentences = requirement_sentences(TEXT)
    left = unanswered(sentences, recorded=["<= 2 %"], delivered="Lobby average 215 lx, minimum 200 lx.")
    assert [s.text for s in left] == [sentences[0].text]
    assert left[0].open == ("5 %",)
    assert unanswered(sentences, recorded=["<= 5 percent", ">= 200 lx", "<= 2 %"], delivered="") == []


def test_unanswered_keeps_order_and_cap():
    many = [Sentence(f"s{n}", quantities(f"at least {n} ft")) for n in range(1, 9)]
    assert [s.text for s in unanswered(many, recorded=[], delivered="", most=5)] == ["s1", "s2", "s3", "s4", "s5"]


def test_a_delivered_bare_number_answers_an_amount():
    sentences = requirement_sentences("Each pump shall deliver at least 120 gpm.")
    assert unanswered(sentences, recorded=[], delivered="pump_id,flow_gpm\nQ-1,120\n") == []
    assert len(unanswered(sentences, recorded=[], delivered="pump_id\nQ-120\n")) == 1
