"""The decision ledger: what was decided, why, from which evidence, and what it feeds."""

from ple.decisions import Decisions

TABLE = {
    "question": "Which conductor ampacity table governs?",
    "choice": "Table 4 of the project electrical specification",
    "why": "the specification governs over a drawing note",
    "rejected": ["the note on sheet E-401"],
    "sources": ["spec/QX-Elec.pdf p4"],
    "feeds": ["R3", "C2"],
}


def test_decide_records_and_updates():
    d = Decisions()
    assert d.decide(TABLE) == (
        "Recorded D1: Which conductor ampacity table governs? Table 4 of the project electrical specification."
        " Feeds R3, C2."
    )
    again = d.decide({**TABLE, "choice": "Table 5", "feeds": "R3, R4"})
    assert again == "Updated D1: Which conductor ampacity table governs? Table 5. Feeds R3, R4."
    assert [x.id for x in d.items()] == ["D1"] and d.items()[0].rejected == ("the note on sheet E-401",)


def test_decide_needs_a_question_and_a_choice():
    d = Decisions()
    assert d.decide({"question": "Which?"}) == "error: choice is required"
    assert d.decide({"choice": "x"}) == "error: question is required"
    assert d.items() == []


def test_feeding_and_precedence_entries():
    d = Decisions()
    d.decide(TABLE)
    made = d.add_precedence("R5", "R7", "specification before drawing", ("spec/QX-Elec.pdf", "dwg/E-401.pdf"))
    assert made.id == "D2" and made.by == "precedence" and made.feeds == ("R5", "R7")
    assert made.question == "Which of R5 and R7 governs?" and made.choice == "R5"
    assert [x.id for x in d.feeding("r3")] == ["D1"] and [x.id for x in d.feeding("R7")] == ["D2"]


def test_block_lists_decisions():
    d = Decisions()
    d.decide(TABLE)
    d.add_precedence("R5", "R7", "specification before drawing", ())
    assert d.block() == (
        "Decisions:\n"
        "- D1 Which conductor ampacity table governs? Table 4 of the project electrical specification (the"
        " specification governs over a drawing note; rejected: the note on sheet E-401)\n"
        "- D2 Which of R5 and R7 governs? R5 (specification before drawing; by the order of precedence)"
    )
    assert Decisions().block() == ""
