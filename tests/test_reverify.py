"""Re-checking each recorded limit against the source it cites."""

import dataclasses

from ple import basis, domain, kb, requirements
from ple.docfacts import Facts
from ple.manifest import Manifest
from ple.units import parse_quantity
from ple.workers import Workers
from tests.test_kb_refs import indexed  # noqa: F401 - the fixture is used by name

CRITERIA = [
    "Design criteria for the QX pump hall. Section 1 covers general items.",
    "Feeder voltage drop shall not exceed 3 %. Cover over conduits shall be at least 25 mm.",
]
CITES = "the source it cites"


async def started(indexed, entries=None):  # noqa: F811
    session = await indexed(entries or {"criteria/QX_Criteria.pdf": CRITERIA})
    await domain.intake(session, Manifest(session.workdir, []), Workers())
    return session


async def record(session, rid, limit, source, status="confirmed"):
    args = {"id": rid, "text": "a requirement", "limit": limit, "source": source, "status": status}
    await domain.call(session, "requirement", args)


def missing(rid: str, limit: str, where: str) -> str:
    return f"{rid}'s limit `{limit}` is not in {where}, {CITES}; read the clause again and correct {rid} or its source."


async def reverified(session) -> list[str]:
    return [line for line in await domain.findings(session, []) if CITES in line]


def test_cited_part():
    sources = ("criteria.pdf p4", "criteria.pdf page 4", "spec.pdf pg. 12", "spec.pdf p. 7", "spec.pdf 2.3", "")
    assert [requirements.cited_part(s) for s in sources] == ["p4", "p4", "p12", "p7", None, None]


def test_mentions_reads_units_and_precision():
    one_inch = parse_quantity("1", "in")
    assert basis.mentions("Cover shall be at least 25 mm.", one_inch, "1 in")
    assert not basis.mentions("Cover shall be at least 40 mm.", one_inch, "1 in")
    three = parse_quantity("3", "%")
    assert basis.mentions("Drop limit (%)\nFeeder 3\nBranch 2", three, "3 %")  # the unit is in a header
    assert not basis.mentions("Table 3. Feeder drop shall not exceed 5 %.", three, "3 %")
    assert basis.mentions("Max drop (%)\nF1 2\nF2 3\nOther feeders: 5 %.", three, "3 %")  # a column beside prose


def test_mentions_reads_fractions_and_feet_and_inches():
    def says(text, number, unit):
        return basis.mentions(text, parse_quantity(number, unit), f"{number} {unit}")

    assert says("Gap shall not exceed 1/2 in.", "0.5", "in")
    assert says('Gap 1/2" max.', "0.5", "in")
    assert says("Clearance 3/4 in. minimum, 2 in typical.", "0.75", "in")
    assert says("Door height 6'-8\".", "80", "in")
    assert says("Door height 6 ft 8 in.", "80", "in")
    assert says("Door height 6'-8\".", "6.67", "ft")
    assert says("Opening 2'-6 1/2\" clear.", "30.5", "in")
    assert not says("Gap shall not exceed 3/8 in.", "0.5", "in")


async def test_limit_found_in_its_source_is_quiet(indexed):  # noqa: F811
    session = await started(indexed)
    await record(session, "R1", "<= 3 %", "criteria/QX_Criteria.pdf p2")
    await record(session, "R2", ">= 25 mm", "criteria/QX_Criteria.pdf page 2")
    assert await reverified(session) == []


async def test_limit_missing_from_its_source_is_reported(indexed):  # noqa: F811
    session = await started(indexed)
    await record(session, "R1", "<= 5 %", "criteria/QX_Criteria.pdf p2")
    await record(session, "R2", ">= 25 mm", "criteria/QX_Criteria.pdf p1")  # on another page: a printed number
    assert await reverified(session) == [missing("R1", "<= 5 %", "criteria/QX_Criteria.pdf p2")]
    for n in range(3, 10):
        await record(session, f"R{n}", f"<= {n + 10} %", "criteria/QX_Criteria.pdf p2")
    assert len(await reverified(session)) == 5


async def test_source_without_a_page_searches_the_whole_document(indexed):  # noqa: F811
    session = await started(indexed)
    await record(session, "R1", ">= 25 mm", "criteria/QX_Criteria.pdf")
    await record(session, "R2", "<= 4 %", "QX_Criteria.pdf section 2")
    assert await reverified(session) == [missing("R2", "<= 4 %", "criteria/QX_Criteria.pdf")]


async def test_source_outside_the_project_is_skipped(indexed):  # noqa: F811
    session = await started(indexed, {"criteria/QX_Criteria.pdf": CRITERIA, "codes/QX_Code.pdf": ["Limit 9 %."]})
    kb.state_for(session).facts["codes/QX_Code.pdf"] = Facts(kind="standard")
    await record(session, "R1", "<= 2 %", "NEC 210.19 informational note")
    await record(session, "R2", "<= 2 %", "other/QX_Missing.pdf p1")
    await record(session, "R3", "<= 2 %", "codes/QX_Code.pdf p1")
    assert await reverified(session) == []


async def test_converted_limit_is_found_in_its_source(indexed):  # noqa: F811
    session = await started(indexed)
    await record(session, "R1", ">= 1 in", "criteria/QX_Criteria.pdf p2")
    await record(session, "R2", ">= 2 in", "criteria/QX_Criteria.pdf p2")
    assert [line.split("'")[0] for line in await reverified(session)] == ["R2"]


async def test_reverify_follows_its_switch(indexed, monkeypatch):  # noqa: F811
    session = await started(indexed)
    await record(session, "R1", "<= 5 %", "criteria/QX_Criteria.pdf p2")
    assert len(await reverified(session)) == 1
    monkeypatch.setenv("PLE_OFF", "reverify")
    assert await reverified(session) == []


async def test_a_source_longer_than_the_read_is_not_judged(indexed, monkeypatch):  # noqa: F811
    session = await started(indexed)
    monkeypatch.setattr(kb, "MAX_SOURCE_CHARS", 40)
    await record(session, "R1", "<= 4 %", "criteria/QX_Criteria.pdf")
    assert await reverified(session) == []


async def test_scanned_pages_not_read_leave_the_source_unjudged(indexed, monkeypatch):  # noqa: F811
    session = await started(indexed)
    index = kb.state_for(session).index
    docs = index.docs()
    monkeypatch.setattr(index, "docs", lambda: [dataclasses.replace(d, scanned=1) for d in docs])
    await record(session, "R1", "<= 4 %", "criteria/QX_Criteria.pdf")
    assert await reverified(session) == []


async def test_text_the_digest_did_not_read_leaves_the_source_unjudged(indexed, monkeypatch):  # noqa: F811
    monkeypatch.setattr(kb, "MAX_TEXT_CHARS", 40)
    text = b"Design criteria for the QX pump hall.\nFeeder voltage drop shall not exceed 3 %.\n"
    session = await started(indexed, {"criteria/QX_Criteria.md": text})
    await record(session, "R1", "<= 4 %", "criteria/QX_Criteria.md")
    assert await reverified(session) == []


async def test_a_limit_stated_by_any_cited_file_is_quiet(indexed):  # noqa: F811
    session = await started(indexed, {"criteria/QX_Criteria.pdf": CRITERIA, "specs/QX_Spec.pdf": ["Part 2. Cables."]})
    await record(session, "R1", "<= 3 %", "specs/QX_Spec.pdf 2.3; criteria/QX_Criteria.pdf p2")
    await record(session, "R2", "<= 4 %", "specs/QX_Spec.pdf 2.3; criteria/QX_Criteria.pdf p2")
    assert await reverified(session) == [missing("R2", "<= 4 %", "specs/QX_Spec.pdf")]


async def test_only_confirmed_limits_are_rechecked(indexed):  # noqa: F811
    session = await started(indexed)
    await record(session, "R1", "<= 14.4 V", "criteria/QX_Criteria.pdf p2", status="inferred")
    await record(session, "R2", "<= 2 %", "criteria/QX_Criteria.pdf p2", status="assumed")
    await record(session, "R3", "<= 2 %", "criteria/QX_Criteria.pdf p2")
    assert [line.split("'")[0] for line in await reverified(session)] == ["R3"]


async def test_same_named_files_in_two_folders_are_not_guessed(indexed):  # noqa: F811
    session = await started(
        indexed, {"archive/QX_Criteria.pdf": ["Drop limit 5 %."], "current/QX_Criteria.pdf": ["Drop limit 3 %."]}
    )
    await record(session, "R1", "<= 3 %", "QX_Criteria.pdf p1")
    assert await reverified(session) == []


async def test_the_stamp_moves_when_scanned_pages_are_read(indexed):  # noqa: F811
    session = await started(indexed)
    before = kb.stamp(session)
    kb.state_for(session).ocr_pages["criteria/QX_Criteria.pdf"] = 2
    assert kb.stamp(session) != before
