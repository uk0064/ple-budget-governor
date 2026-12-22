"""The drawing graph: where sheets, callouts and tags are defined and mentioned across the project."""

import asyncio

import pytest

from ple import documents, kb
from ple.manifest import Manifest
from ple.workers import Workers
from tests import digest_files as files
from tests.test_kb_tools import FLASH, FakeSession


def tree(tmp_path, entries: dict[str, list[str] | bytes]):
    root = tmp_path / "work"
    for rel, pages in entries.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_bytes(pages if isinstance(pages, bytes) else files.vector_pdf(pages))
    return root


@pytest.fixture
async def indexed(tmp_path, monkeypatch):
    monkeypatch.setenv("MODEL_NAME", FLASH)
    sessions = []

    async def make(entries):
        root = tree(tmp_path, entries)
        session = FakeSession(root)
        paths = [str(p) for p in root.rglob("*") if p.is_file()]
        register = documents.build(str(root), paths)
        await kb.intake(session, Manifest(session.workdir, []), Workers(), register=register)
        await asyncio.wait_for(asyncio.shield(kb.state_for(session).task), 120)
        sessions.append(session)
        return session

    yield make
    for session in sessions:
        await kb.close(session)


PLAN = [
    "SHEET A-201 REV B 2031-01-02\nSEE DETAIL 3/S-501 FOR THE PARAPET.\nAHU-1 AND AHU-2 ON THE ROOF; AHU-1 SERVES HALL 4.",
    "AHU-1 CURB DETAIL.",
]
DETAILS = ["SHEET S-501 REV A 2031-01-03\nPARAPET DETAILS."]


async def test_kb_refs_defined_and_mentioned(indexed):
    session = await indexed({"project/A-201_Plan.pdf": PLAN, "project/S-501_Details.pdf": DETAILS})
    answer = await kb.call(session, "kb_refs", {"name": "S-501"})
    assert "S-501 is defined in project/S-501_Details.pdf p1" in answer
    assert "project/A-201_Plan.pdf: callout p1 (3/S-501)" in answer


async def test_kb_refs_counts_per_page(indexed):
    session = await indexed({"project/A-201_Plan.pdf": PLAN})
    answer = await kb.call(session, "kb_refs", {"name": "ahu1"})
    assert "AHU-1 is defined in no project file" in answer
    assert "project/A-201_Plan.pdf: mentions p1 (2), p2 (1)" in answer


async def test_kb_refs_marks_superseded(indexed):
    old = [PLAN[0].replace("REV B 2031-01-02", "REV A 2030-11-20")]
    session = await indexed({"project/A-201_Plan.pdf": PLAN, "project/Superseded/A-201_Plan_old.pdf": old})
    answer = await kb.call(session, "kb_refs", {"name": "AHU-2"})
    assert (
        "project/Superseded/A-201_Plan_old.pdf [not current: older revision of A-201 (rev A; rev B is project/A-201_Plan.pdf)]: mentions p1 (1)"
        in answer
    )
    assert "project/A-201_Plan.pdf: mentions p1 (1)" in answer
    answer = await kb.call(session, "kb_refs", {"name": "A-201"})
    assert "[not current: older revision of A-201 (rev A; rev B is project/A-201_Plan.pdf)]" in answer


async def test_kb_refs_unknown_suggests_close_names(indexed):
    session = await indexed({"project/A-201_Plan.pdf": PLAN})
    answer = await kb.call(session, "kb_refs", {"name": "AHU-3"})
    assert answer.startswith("no project file mentions AHU-3") and "AHU-1" in answer


async def test_reconcile_missing_sheet_and_two_current(indexed):
    session = await indexed(
        {
            "project/A-201_Plan.pdf": PLAN,
            "project/A-201_Plan_copy.pdf": ["SHEET A-201 REV B 2031-01-02\nCOPY."],
            "project/Cover.pdf": ["DRAWING INDEX\nA-201 ROOF PLAN\nA-305 WALL SECTIONS"],
        }
    )
    lines = kb.reconcile(session)
    assert any(line.startswith("S-501 is called out (project/A-201_Plan.pdf p1: 3/S-501)") for line in lines)
    assert any(line.startswith("A-305 is listed in the drawing index of project/Cover.pdf") for line in lines)
    assert any("A-201 is defined by more than one current file" in line for line in lines)


async def test_kb_refs_shows_table_rows(indexed):
    units = files.xlsx_sheets({"Units": [["Tag", "kW", "Area"], ["AHU-1", 15, "Hall 4"], ["AHU-2", 9, "Hall 5"]]})
    session = await indexed({"project/A-201_Plan.pdf": PLAN, "project/units.xlsx": units})
    answer = await kb.call(session, "kb_refs", {"name": "AHU-1"})
    assert "project/units.xlsx: table Units row 2 (AHU-1 | 15 | Hall 4)" in answer
    assert "units.xlsx: mentions" not in answer


async def test_reconcile_stated_page_count(indexed):
    session = await indexed({"project/Memo.pdf": ["Site memo, page 1 of 3", "Second page."]})
    assert "project/Memo.pdf says it has 3 pages; 2 were read" in kb.reconcile(session)


async def test_a_document_defines_its_own_number(indexed):
    session = await indexed({"project/QX-PN-02_Units.pdf": ["UNIT ELEVATIONS\nQX-PN-02 REV 2", "UNIT U-7."]})
    answer = await kb.call(session, "kb_refs", {"name": "QX-PN-02"})
    assert answer.startswith("QX-PN-02 is defined in project/QX-PN-02_Units.pdf p1")


async def test_reconcile_a_sheet_in_two_formats_is_not_two_current(indexed):
    session = await indexed(
        {
            "project/A-201_Plan.pdf": PLAN,
            "project/A-201_Plan.txt": b"SHEET A-201 REV B 2031-01-02\nAHU-1 ON THE ROOF.\n",
            "project/S-501_Details.pdf": DETAILS,
        }
    )
    assert not [line for line in kb.reconcile(session) if "more than one current file" in line]


async def test_a_cut_drawing_graph_is_reported(indexed, monkeypatch):
    from ple import docfacts

    monkeypatch.setattr(docfacts, "REF_LIMIT", 5)
    pages = [f"SHEET M-{n:03d}\nUnits " + " ".join(f"AHU-{n}{k}" for k in range(4)) for n in range(1, 6)]
    session = await indexed({"dwg/Mech_set.pdf": pages})
    answer = await kb.call(session, "kb_refs", {"name": "M-005"})
    assert answer.startswith("M-005 is defined in dwg/Mech_set.pdf p5")
    assert "Counts may be incomplete: dwg/Mech_set.pdf: mentions cut at 5 per file; 15 more from p2 on" in answer
    listing = await kb.call(session, "kb_read", {"path": "dwg/Mech_set.pdf"})
    assert "drawing graph: mentions cut at 5 per file" in listing


async def test_reconcile_skips_undefined_sheets_when_definitions_were_cut(indexed, monkeypatch):
    from ple import docfacts

    monkeypatch.setattr(docfacts, "REF_LIMIT", 2)
    session = await indexed(
        {
            "dwg/Mech_set.pdf": ["SHEET M-001\nPLAN", "SHEET M-002\nPLAN", "SHEET M-003\nPLAN"],
            "dwg/A-001_Site.pdf": ["SHEET A-001\nSee sheet M-003 for the plant."],
        }
    )
    assert not [line for line in kb.reconcile(session) if "no project file defines it" in line]


async def test_coverage_needs_current_criteria(indexed):
    session = await indexed(
        {
            "criteria/QX_Design_Criteria_RevA.txt": b"Feeder voltage drop shall not exceed 5 %.\n",
            "criteria/QX_Design_Criteria_RevB.txt": b"Feeder voltage drop shall not exceed 3 %.\nThe lobby is bright.\n",
            "reports/QX_Load_Study.txt": b"The main feeder shall carry at least 400 A.\n",
        }
    )
    found = kb.requirement_sentences(session)
    assert [s.text for s in found] == ["Feeder voltage drop shall not exceed 3 %."]
    assert found[0].where.startswith("criteria/QX_Design_Criteria_RevB.txt ")
