"""The task's fingerprint and the playbooks it picks."""

import re

from ple import orchestrator
from ple.playbooks import LINES, choose, fingerprint, lines
from tests.test_orchestrator import Spend, run

MIXED = (
    "Choose the lowest-cost duct layout for the QX annex that keeps every branch under its pressure limit."
    " Write the layout generator to `out/layout.py`. Write a short design memo to `out/memo.md`."
)


def test_fingerprint_reads_formats_and_objective():
    fp = fingerprint(MIXED, ["out/layout.py", "out/memo.md"], ["/task/plans.pdf", "/task/loads.xlsx"])
    assert fp.formats == (".md", ".py")
    assert fp.executable and fp.memo and fp.objective
    assert fp.inputs == (".pdf", ".xlsx")
    assert fp.disciplines == ("mechanical",)
    plain = fingerprint("Size the feeders and write `out/sizes.csv`.", ["out/sizes.csv"], [])
    assert not (plain.executable or plain.memo or plain.objective)
    assert plain.disciplines == ("electrical",)


def test_mixed_task_gets_both_playbooks_in_order():
    assert choose(fingerprint(MIXED, ["out/layout.py", "out/memo.md"], [])) == ["design", "memo"]
    review = "Review the submittal and answer each comment in `out/responses.docx`."
    assert choose(fingerprint(review, ["out/responses.docx"], [])) == ["review"]
    depth = "Minimize the beam depth that meets the deflection limit; write `out/b.json`."
    assert choose(fingerprint(depth, ["out/b.json"], [])) == ["design"]
    assert choose(fingerprint("Size the feeders; write `out/sizes.csv`.", ["out/sizes.csv"], [])) == ["calc"]


def test_a_memo_only_task_runs_the_memo_playbook():
    memo = "Verify the QX footing settlement and write the memo to `out/settlement.md`."
    assert choose(fingerprint(memo, ["out/settlement.md"], [])) == ["memo"]
    assert choose(fingerprint("Write the basis of design to `out/basis.md`.", ["out/basis.md"], [])) == ["memo"]


async def briefs(tmp_path, instruction):
    tmp_path.mkdir(exist_ok=True)
    seen = {}

    async def solve(session):
        seen["schedule"] = orchestrator.schedule_note(session, Spend())
        seen["compute"] = await orchestrator.before_call(session, Spend(spent_usd=0.21))
        seen["check"] = await orchestrator.before_call(session, Spend(spent_usd=0.72))

    await run(tmp_path, solve, instruction)
    return seen


async def test_playbook_lines_reach_the_schedule_and_briefs(tmp_path):
    instruction = MIXED.replace("`out/", f"`{tmp_path}/out/")
    seen = await briefs(tmp_path, instruction)
    design, review = LINES["design"], LINES["memo"]
    assert f"\n{design['schedule']} {review['schedule']}" in seen["schedule"]
    assert seen["compute"].endswith(f" {design['compute']} {review['compute']}")
    assert f" {design['check']} {review['check']}" in seen["check"]


async def test_playbook_follows_its_switch(tmp_path, monkeypatch):
    instruction = f"Size the feeders; write `{tmp_path}/out/sizes.csv`."
    on = await briefs(tmp_path / "on", instruction.replace(str(tmp_path), str(tmp_path / "on")))
    assert LINES["calc"]["schedule"] in on["schedule"] and LINES["calc"]["compute"] in on["compute"]
    monkeypatch.setenv("PLE_OFF", "playbook")
    off = await briefs(tmp_path / "off", instruction.replace(str(tmp_path), str(tmp_path / "off")))
    assert not any(LINES["calc"][part] in off[part] for part in ("schedule", "compute", "check"))


def test_limit_words_are_not_objectives():
    for text in (
        "The conductor ampacity is at least 125% of the continuous load.",
        "Keep a minimum clearance of 36 in in front of panel QX-1.",
        "The maximum allowed voltage drop is 3%.",
        "Pick the smallest conductor that meets both limits.",
    ):
        assert not fingerprint(text, ["out/a.csv"], []).objective, text
    for text in (
        "Minimize the total duct length of the QX annex.",
        "Find the least-cost pump arrangement.",
        "Choose the cheapest option that carries the loads.",
        "Give the optimal number of chillers.",
    ):
        assert fingerprint(text, ["out/a.csv"], []).objective, text


def test_review_needs_review_items():
    for text in (
        "Review the attached drawings, calculate the panel demand load and write a memo to `out/load.docx`.",
        "Write the section with its Part 1 submittals and quality assurance to `out/spec.docx`.",
        "The project folder holds the QX letters, an RFI log and `mail/` (RFI responses).",
    ):
        assert not fingerprint(text, ["out/x.docx"], []).review, text
    for text in (
        "Answer each review comment in the log.",
        "Give a disposition for every RFI.",
        "Respond to each RFI in the register.",
        "Check the shop drawing markups against the specification.",
    ):
        assert fingerprint(text, ["out/x.docx"], []).review, text


def test_no_schedule_line_says_what_kind_of_task_it_is():
    for name, parts in LINES.items():
        assert not re.search(r"\bThis (?:is|task)\b", parts["schedule"]), name


def test_a_memo_beside_code_gets_memo_lines_unless_it_answers_review_items():
    memo = "Write the router to `out/route.py`. Write a short method note to `out/method.md`."
    assert choose(fingerprint(memo, ["out/route.py", "out/method.md"], [])) == ["design", "memo"]
    answers = "Write the router to `out/route.py`. Answer each review comment in `out/method.md`."
    assert choose(fingerprint(answers, ["out/route.py", "out/method.md"], [])) == ["design", "review"]
    assert "disposition" not in lines(["design", "memo"], "compute") + lines(["design", "memo"], "schedule")


ZIPPED = (
    "Write your deliverable to `{root}/out/package.zip`.\n\n## Deliverables\n"
    "1. `route.py` — the router\n2. `method.md` — a short method note\n"
)


async def test_zip_members_count_in_the_fingerprint(tmp_path):
    seen = await briefs(tmp_path, ZIPPED.format(root=tmp_path))
    assert LINES["design"]["schedule"] in seen["schedule"]


def test_gates_are_read_and_add_lines():
    for text in (
        "Route the cable trays clash-free through the QX plant room.",
        "Every load must be served from a panel on the same floor.",
        "All pumps are connected to the header; the layout is pass/fail.",
    ):
        fp = fingerprint(text, ["out/r.json"], [])
        assert fp.gates, text
        assert choose(fp)[-1] == "gates"
    plain = fingerprint("Check the clearance at panel QX-1 and write `out/r.json`.", ["out/r.json"], [])
    assert not plain.gates and "gates" not in choose(plain)
    assert not fingerprint("Tabulate each feeder with its connected load.", ["out/r.json"], []).gates


def test_a_gate_needs_must_shall_or_no_wording():
    for text in ("All pumps shall be connected to the QX header.", "No room may be left unserved by the QX AHU."):
        assert fingerprint(text, ["out/r.json"], []).gates, text
    for text in ("All pumps are connected to the existing QX header.", "Each room is served by the QX AHU today."):
        assert not fingerprint(text, ["out/r.json"], []).gates, text
    assert lines(["calc", "gates"], "compute").endswith(LINES["gates"]["compute"])
