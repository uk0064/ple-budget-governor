from ple import skills

FAMILIES = [
    "cable-sizing",
    "cooling-load",
    "fire-protection",
    "ifc-authoring",
    "life-cycle-cost",
    "load-and-lateral",
    "plan-review",
    "settlement-memo",
    "specification-writing",
]


def test_cards_parse_and_stay_short():
    cards = skills.load()
    assert [c.name for c in cards] == FAMILIES
    for card in cards:
        assert len(card.signals) >= 8 and card.files and all(f.startswith(".") for f in card.files)
        assert card.text.startswith(f"# {card.title}\n1. ")
        assert len(card.text.split()) <= 250


def test_card_picked_by_signals():
    instruction = (
        "Size the feeder conductors for panel LP-2, and check voltage drop and the breaker on each branch circuit."
    )
    picked = skills.pick(instruction, ["docs/QX_Panel_Schedule.pdf", "out/sizing.xlsx"])
    assert [c.name for c in picked] == ["cable-sizing"]
    assert skills.render(picked).startswith("\n\nMethods that fit this task:\n\n# Cable and feeder sizing\n1. ")


def test_no_card_below_the_threshold():
    assert skills.pick("Prepare a response to the owner.", ["a.pdf", "b.xlsx", "c.docx"]) == []  # file types count once
    assert skills.pick("", []) == []
    assert skills.render([]) == ""


def test_at_most_two_cards_best_first():
    instruction = (
        "Check the wind and seismic base shear, the diaphragm and shear wall load path, then the footing bearing and"
        " settlement for the soil in the geotechnical report; summarize the plan check comments."
    )
    picked = skills.pick(instruction, ["geo/QX_logs.pdf"])
    assert [c.name for c in picked] == ["load-and-lateral", "settlement-memo"]
    assert [c.name for c in skills.pick(instruction, [], most=1)] == ["load-and-lateral"]


def test_skills_follow_their_switch(monkeypatch):
    class Task:  # the guard keeps its state by weak reference
        instruction = "Model the storey elements in IFC and run a clash check; write out/model.ifc."

    session = Task()
    monkeypatch.setattr(skills.guard, "state_for", lambda s: object())  # a trial the guard runs
    assert "# IFC model work" in skills.note(session)
    monkeypatch.setenv("PLE_OFF", "skills")
    assert skills.note(session) == ""


def test_generic_words_add_no_second_card():
    instruction = (
        "Size the feeder conductors and breakers for panel QX-2, check voltage drop and conduit fill on each branch"
        " circuit, and list the products, execution and warranty notes."
    )
    assert [c.name for c in skills.pick(instruction, ["a.pdf", "b.xlsx"])] == ["cable-sizing"]


def test_a_tie_goes_to_the_card_with_more_signal_words():
    instruction = "Check the footing settlement against the soil; give a disposition for each deficiency."
    assert [c.name for c in skills.pick(instruction, ["out/memo.docx"])] == ["settlement-memo", "plan-review"]


def test_a_second_card_needs_half_the_first_cards_score():
    instruction = (
        "Size the feeder conductors and breakers for panel QX-2, check voltage drop, derating and conduit fill on"
        " each branch circuit and the short circuit rating; give a disposition for each deficiency."
    )
    assert [c.name for c in skills.pick(instruction, ["a.pdf"])] == ["cable-sizing"]


def test_the_cable_card_gives_current_in_amperes():
    (card,) = [c for c in skills.load() if c.name == "cable-sizing"]
    assert "1000 x kVA / (sqrt(3) x V)" in card.text


def test_cooling_and_fire_cards_are_picked():
    cooling = (
        "Find the QX hall's cooling load and the supply airflow and chilled water flow for each CRAH at a 20 F delta T."
    )
    assert [c.name for c in skills.pick(cooling, ["docs/QX_loads.xlsx"])][:1] == ["cooling-load"]
    fire = "Check the sprinkler hydraulics: K-factor flows, Hazen-Williams friction loss and the design area density."
    assert [c.name for c in skills.pick(fire, ["docs/QX_riser.pdf"])][:1] == ["fire-protection"]
