"""The document register: versions and status marks read from file and folder names."""

from devtools.fake_eval.sandbox import LocalSandbox
from ple.docfacts import Facts, Listing, Statement
from ple.documents import build, cited, precedence, scan


def reg(*paths):
    return build("/w", [f"/w/{p}" for p in paths])


def test_revisions_rank_within_a_family():
    r = reg("specs/Pump_Spec_RevA.pdf", "specs/Pump_Spec_RevB.pdf", "specs/Pump_Spec.pdf")
    assert r.older() == {
        "specs/Pump_Spec_RevA.pdf": "specs/Pump_Spec_RevB.pdf",
        "specs/Pump_Spec.pdf": "specs/Pump_Spec_RevB.pdf",
    }


def test_numbers_dates_and_versions_rank():
    assert reg("Load_Calc_Rev1.xlsx", "Load_Calc_Rev3.xlsx").older() == {"Load_Calc_Rev1.xlsx": "Load_Calc_Rev3.xlsx"}
    assert reg("2025-03-01_Memo.docx", "2025-06-11_Memo.docx").older() == {
        "2025-03-01_Memo.docx": "2025-06-11_Memo.docx"
    }
    assert reg("20250301_Memo.docx", "20250611_Memo.docx").older() == {"20250301_Memo.docx": "20250611_Memo.docx"}
    assert reg("Plan_v1.pdf", "Plan_v2.pdf").older() == {"Plan_v1.pdf": "Plan_v2.pdf"}
    assert reg("Pump_REV_C.pdf", "Pump_rev 4.pdf", "Pump_REVD.pdf").older() == {}  # letters and numbers mixed


def test_status_marks_from_names_and_folders():
    r = reg(
        "dwg/Superseded/E-201.pdf", "dwg/E-201.pdf", "rpt/Soils_draft.pdf", "rpt/Soils.pdf", "old/90_archive/Site.pdf"
    )
    assert r.flagged()["dwg/Superseded/E-201.pdf"].startswith("in a folder marked superseded")
    assert "rpt/Soils_draft.pdf" in r.older()
    assert "old/90_archive/Site.pdf" in r.flagged()
    assert "dwg/E-201.pdf" not in r.flagged() and "rpt/Soils.pdf" not in r.flagged()


def test_current_beats_original():
    assert reg("Terms_original.pdf", "Terms_current.pdf").older() == {"Terms_original.pdf": "Terms_current.pdf"}


def test_words_that_contain_rev_are_not_revisions():
    r = reg("Review_Memo.docx", "Revenue_Model.xlsx", "Reverse_Grade.pdf", "Holdings_Gold.pdf")
    assert r.older() == {}
    assert r.flagged() == {}
    assert all(d.revision is None for d in r.docs)


def test_different_sheets_are_not_one_family():
    assert reg("E-201_RevA.pdf", "E-202_RevB.pdf").older() == {}


def test_bare_years_are_editions_not_versions():
    assert reg("Code_2018.pdf", "Code_2021.pdf").older() == {}


def test_change_documents_are_listed_not_flagged():
    r = reg(
        "bid/ADD-01.pdf", "bid/ADD-02.pdf", "bid/Amendment_1.pdf", "rfi/RFI_014_Response.pdf", "Transmittal_log.xlsx"
    )
    assert r.flagged() == {}
    assert sum(d.change_doc for d in r.docs) == 5


def test_unclear_order_flags_nothing():
    assert reg("Plan_RevA.pdf", "Plan_Rev2.pdf").older() == {}


def test_note_format():
    note = reg("specs/Pump_Spec_RevA.pdf", "specs/Pump_Spec_RevB.pdf", "bid/ADD-01.pdf").note()
    assert note.startswith("Project files: 3 under /w.\n")
    assert "- specs/Pump_Spec_RevB.pdf: latest of 2 versions (older: specs/Pump_Spec_RevA.pdf)" in note
    assert (
        "Documents that change other documents (read them before relying on what they change):\n- bid/ADD-01.pdf"
        in note
    )


def test_note_lists_marks_outside_families():
    note = reg("rpt/Soils_prelim.pdf", "old/Superseded/Grading.pdf").note()
    assert "- rpt/Soils_prelim.pdf: marked prelim" in note
    assert "- old/Superseded/Grading.pdf: in a folder marked superseded" in note


def test_note_is_empty_when_nothing_is_flagged():
    assert reg("a.pdf", "b.xlsx").note() == ""


def test_note_is_capped():
    paths = [f"s/Part{i}_RevA.pdf" for i in range(60)] + [f"s/Part{i}_RevB.pdf" for i in range(60)]
    lines = reg(*paths).note(max_lines=40).splitlines()
    assert len(lines) <= 40
    assert lines[-1].startswith("- and ") and lines[-1].endswith(" more")


def test_find_resolves_paths_and_unique_basenames():
    r = reg("specs/Pump_Spec_RevA.pdf", "a/x.pdf", "b/x.pdf")
    assert r.find("/w/specs/Pump_Spec_RevA.pdf").path == "specs/Pump_Spec_RevA.pdf"
    assert r.find("specs/Pump_Spec_RevA.pdf").path == "specs/Pump_Spec_RevA.pdf"
    assert r.find("pump_spec_reva.pdf").path == "specs/Pump_Spec_RevA.pdf"
    assert r.find("x.pdf") is None
    assert r.find("nowhere.pdf") is None


async def test_scan_handles_odd_names_and_caps(tmp_path):
    root = tmp_path / "work"
    for rel in [
        "Cost Estimates/Unit Costs #2.pdf",
        "naïve/Ünïcode_RevA.pdf",
        "naïve/Ünïcode_RevB.pdf",
        ".hidden/x.pdf",
    ]:
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text("x")
    (root / "out").mkdir()
    (root / "out" / "result.csv").write_text("a\n")
    (root / "bulk").mkdir()
    for i in range(3100):
        (root / "bulk" / f"f{i:04d}.txt").write_text("x")
    r = await scan(LocalSandbox(root), str(root), exclude=[str(root / "out")])
    paths = {d.path for d in r.docs}
    assert len(r.docs) == 3000
    assert r.truncated == 103
    assert not any(p.startswith((".hidden", "out/")) for p in paths)
    full = await scan(LocalSandbox(root), str(root), exclude=[str(root / "out")], max_files=4000)
    names = {d.path for d in full.docs}
    assert "Cost Estimates/Unit Costs #2.pdf" in names and "naïve/Ünïcode_RevA.pdf" in names
    assert full.older() == {"naïve/Ünïcode_RevA.pdf": "naïve/Ünïcode_RevB.pdf"}
    assert len(r.note().splitlines()) <= 40


async def test_scan_of_a_missing_root_is_empty(tmp_path):
    (tmp_path / "work").mkdir()
    r = await scan(LocalSandbox(tmp_path / "work"), str(tmp_path / "nothing-here"), exclude=[])
    assert r.docs == [] and r.note() == ""


def test_the_note_stays_short_when_a_family_is_huge():
    paths = [f"/w/sites/site{i:03d}/Load_Calc.xlsx" for i in range(400)]
    paths += [f"/w/logs/Daily_Log_2025-{m:02d}-{d:02d}.pdf" for m in range(1, 13) for d in range(1, 29)]
    paths += ["/w/spec/Spec_RevA.pdf", "/w/spec/Spec_RevB.pdf"]
    note = build("/w", paths).note()
    assert len(note) <= 4000
    assert max(len(line) for line in note.splitlines()) <= 400
    assert "- spec/Spec_RevB.pdf: latest of 2 versions (older: spec/Spec_RevA.pdf)" in note
    assert "and 395 more" in note


def test_cited_finds_flagged_names_in_text():
    r = reg("specs/Pump_Spec_RevA.pdf", "specs/Pump_Spec_RevB.pdf")
    assert cited(r, "Basis: pump_spec_reva.pdf, section 2") == [
        ("specs/Pump_Spec_RevA.pdf", "older version of specs/Pump_Spec_RevB.pdf")
    ]
    assert cited(r, "Basis: Pump_Spec_RevB.pdf") == []


def test_cited_ignores_a_name_shared_with_a_current_file():
    r = reg("dwg/Superseded/E-201.pdf", "dwg/E-201.pdf")
    assert cited(r, "See E-201.pdf, detail 3.") == []


def with_facts(entries: dict):
    r = reg(*entries)
    for rel, f in entries.items():
        if f is not None:
            r.add_facts(rel, f)
    return r


TR = "admin/TR-031_Transmittal.pdf"


def transmittal(*rows, status=None):
    listings = tuple(Listing(n, rv, "", st, "p1", f"{n} {rv} {st}") for n, rv, st in rows)
    return Facts(number="TR-031", kind="change", date="2031-04-02", status=status, listings=listings)


def drawing(number, rev=None, date="", status=None):
    return Facts(number=number, revision=rev, date=date, status=status, kind="drawing", sheets=(number,))


def test_listing_flags_the_matching_revision():
    r = with_facts({"dwg/E-210_Lighting.dxf": drawing("E-210", "C"), TR: transmittal(("E-210", "C", "superseded"))})
    reason = r.flagged()["dwg/E-210_Lighting.dxf"]
    assert "TR-031_Transmittal.pdf lists E-210 rev C as superseded" in reason
    assert TR not in r.flagged()


def test_listing_needs_a_matching_revision():
    r = with_facts(
        {
            "dwg/E-210_Lighting.dxf": drawing("E-210", "D"),
            "dwg/M-302_Plant.dxf": drawing("M-302"),
            "dwg/M-305_North.dxf": drawing("M-305"),
            "dwg/M-305_South.dxf": drawing("M-305"),
            TR: transmittal(("E-210", "C", "superseded"), ("M-302", None, "void"), ("M-305", None, "superseded")),
        }
    )
    assert set(r.flagged()) == {"dwg/M-302_Plant.dxf"}


def test_statement_flags_the_named_revision():
    criteria = Facts(
        number="QX-CRIT-07",
        revision="3",
        kind="criteria",
        statements=(Statement("supersedes", "p1", "supersedes Revision 1 of 2 May 2029"),),
    )
    letter = Facts(
        number="AHJ-22",
        kind="correspondence",
        statements=(Statement("supersedes", "p1", "This letter supersedes memo PRE-031 of 2029."),),
    )
    r = with_facts(
        {
            "c/QX-CRIT-07_Criteria.pdf": criteria,
            "c/QX-CRIT-07_Criteria_first.pdf": Facts(number="QX-CRIT-07", revision="1", kind="criteria"),
            "mail/AHJ-22_Letter.pdf": letter,
            "mail/PRE-031_Memo.pdf": Facts(number="PRE-031", kind="correspondence"),
        }
    )
    flagged = r.flagged()
    assert "c/QX-CRIT-07_Criteria.pdf p1 says" in flagged["c/QX-CRIT-07_Criteria_first.pdf"]
    assert "mail/AHJ-22_Letter.pdf p1 says" in flagged["mail/PRE-031_Memo.pdf"]
    assert "c/QX-CRIT-07_Criteria.pdf" not in flagged and "mail/AHJ-22_Letter.pdf" not in flagged


def test_flagged_document_statements_do_not_count():
    old = Facts(
        number="AHJ-20",
        kind="correspondence",
        status="superseded",
        statements=(Statement("supersedes", "p1", "This letter supersedes memo PRE-031."),),
    )
    r = with_facts({"mail/AHJ-20_Letter.pdf": old, "mail/PRE-031_Memo.pdf": Facts(number="PRE-031")})
    assert set(r.flagged()) == {"mail/AHJ-20_Letter.pdf"}
    assert "says superseded" in r.flagged()["mail/AHJ-20_Letter.pdf"]


def test_content_revision_orders_a_family():
    r = with_facts(
        {"dwg/S-201_Framing.dxf": drawing("S-201", "C"), "dwg/S-201_Framing_copy.dxf": drawing("S-201", "B")}
    )
    assert r.flagged() == {
        "dwg/S-201_Framing_copy.dxf": "older revision of S-201 (rev B; rev C is dwg/S-201_Framing.dxf)"
    }


def test_content_revision_wins_over_the_name():
    r = with_facts({"dwg/S-201_RevB.dxf": drawing("S-201", "C"), "dwg/S-201_RevC.dxf": drawing("S-201", "B")})
    assert set(r.flagged()) == {"dwg/S-201_RevC.dxf"}
    assert any("dwg/S-201_RevB.dxf" in line and "title block says rev C" in line for line in r.unclear())


def test_same_sheet_without_order_is_unclear():
    r = with_facts(
        {
            "dwg/S-301_a.dxf": drawing("S-301", "A"),
            "dwg/S-301_b.dxf": drawing("S-301", "A"),
            "dwg/S-302_a.dxf": drawing("S-302", "2"),
            "dwg/S-302_b.dxf": drawing("S-302", "B"),
            "rep/WT-07_Study.pdf": Facts(number="WT-07", kind="report"),
            "rep/WT-07_Appendix.pdf": Facts(number="WT-07", kind="report"),
        }
    )
    assert r.flagged() == {}
    unclear = r.unclear()
    assert len(unclear) == 2 and any("S-301" in u for u in unclear) and any("S-302" in u for u in unclear)


def test_current_listing_clears_a_folder_flag():
    r = with_facts({"dwg/old/E-400.dxf": drawing("E-400", "B"), TR: transmittal(("E-400", "B", "for construction"))})
    assert r.flagged() == {}
    ok, why = r.current("dwg/old/E-400.dxf")
    assert ok and "lists E-400 rev B as for construction" in why
    assert "dwg/old/E-400.dxf: current" in r.content_note()


def test_a_name_flag_stays_without_content():
    r = with_facts({"dwg/Superseded/E-500.dxf": drawing("E-500", "A")})
    assert r.flagged() == {"dwg/Superseded/E-500.dxf": "in a folder marked superseded"}


def test_precedence_by_kind_then_status_then_date():
    assert precedence(Facts(kind="change"), Facts(kind="specification"))[0] == 1
    assert precedence(Facts(kind="drawing"), Facts(kind="specification"))[0] == -1
    a = Facts(kind="drawing", status="for construction", date="2030-01-01")
    b = Facts(kind="drawing", status="for review", date="2031-01-01")
    assert precedence(a, b) == (1, "for construction beats for review")
    c = Facts(kind="drawing", status="for review", date="2030-01-01")
    assert precedence(b, c) == (1, "later date (2031-01-01 after 2030-01-01)")
    assert precedence(Facts(kind="drawing"), Facts(kind="drawing"))[0] == 0


def test_cited_by_number_and_revision():
    r = with_facts(
        {
            "dwg/A-101_Roof.dxf": drawing("A-101", "C"),
            "archive/A-101_Roof_old.dxf": drawing("A-101", "A"),
            "dwg/A-301_Elev.dxf": drawing("A-301", "A"),
            "pnl/QX-PN-01_Units.xlsx": Facts(number="QX-PN-01", kind="schedule"),
            TR: transmittal(("A-101", "A", "superseded"), ("QX-PN-01", None, "void")),
        }
    )
    assert [p for p, _ in cited(r, "Basis: A-101 Rev A, roof edge")] == ["archive/A-101_Roof_old.dxf"]
    assert cited(r, "Roof per A-101 Rev C and A-301 Rev A.") == []
    assert [p for p, _ in cited(r, "Panels per QX-PN-01.")] == ["pnl/QX-PN-01_Units.xlsx"]
    assert cited(r, "Roof per A-101.") == []


def test_find_by_number_and_revision():
    r = with_facts(
        {
            "dwg/A-101_Roof.dxf": drawing("A-101", "C"),
            "archive/A-101_Roof_old.dxf": drawing("A-101", "A"),
            TR: transmittal(("A-101", "A", "superseded")),
        }
    )
    assert r.find("A-101 Rev A").path == "archive/A-101_Roof_old.dxf"
    assert r.find("A-101").path == "dwg/A-101_Roof.dxf"
    assert r.find("A-101 rev Z") is None


def test_content_note_lists_flags_statements_and_precedence_clause():
    spec = Facts(
        number="QX-SPEC-1",
        kind="specification",
        statements=(
            Statement("precedence", "p2", "In the event of a conflict, addenda govern over these specifications."),
            Statement("supersedes", "p3", "This section supersedes the 2029 commissioning memo."),
        ),
    )
    r = with_facts(
        {"spec/QX-SPEC-1.pdf": spec, "dwg/E-210_L.dxf": drawing("E-210", "C"), TR: transmittal(("E-210", "C", "void"))}
    )
    note = r.content_note()
    assert "dwg/E-210_L.dxf: not current (admin/TR-031_Transmittal.pdf lists E-210 rev C as void)" in note
    assert "Order of precedence stated in spec/QX-SPEC-1.pdf p2" in note
    assert "spec/QX-SPEC-1.pdf p3: This section supersedes the 2029 commissioning memo." in note


def test_without_facts_the_register_is_unchanged():
    r = reg("specs/Pump_Spec_RevA.pdf", "specs/Pump_Spec_RevB.pdf")
    assert r.flagged() == {"specs/Pump_Spec_RevA.pdf": "older version of specs/Pump_Spec_RevB.pdf"}
    assert r.content_note() == "" and r.unclear() == []


def test_statements_in_a_published_standard_are_left_out():
    code = Facts(
        kind="standard",
        statements=(
            Statement("supersedes", "p7", "Superseding: QX-SPEC-1 and Change 1 of this criteria."),
            Statement("precedence", "p54", "Where referenced standards conflict, this criteria shall govern."),
        ),
    )
    r = with_facts(
        {"lib/UFC_9-100-01.pdf": code, "spec/QX-SPEC-1.pdf": Facts(number="QX-SPEC-1", kind="specification")}
    )
    assert r.flagged() == {} and r.content_note() == ""


def test_listing_flags_the_only_file_whose_revision_is_unknown():
    sched = "sched/VX-SCH-2_Fixtures_2030.xlsx"
    r = with_facts(
        {sched: Facts(number="VX-SCH-2", kind="schedule"), TR: transmittal(("VX-SCH-2", "2030-02", "superseded"))}
    )
    assert r.flagged()[sched] == f"{TR} lists VX-SCH-2 rev 2030-02 as superseded (the file states no revision)"


def test_an_unknown_revision_stays_when_another_revision_is_listed_current():
    rows = (("E-210", "C", "superseded"), ("E-210", "D", "for construction"))
    r = with_facts({"dwg/E-210_L.pdf": Facts(number="E-210", kind="drawing"), TR: transmittal(*rows)})
    assert "dwg/E-210_L.pdf" not in r.flagged()


# What the reviewed register must not do: mark a current document not current.


def page(*texts, fmt="pdf", tables=()):
    return {
        "format": fmt,
        "parts": [{"id": f"p{n}", "title": "", "text": t, "source": "vector"} for n, t in enumerate(texts, 1)],
        "tables": [{"id": tid, "part": part, "rows": rows} for tid, part, rows in tables],
        "quality": {"notes": [], "scale_notes": []},
        "error": "",
    }


def from_digests(entries: dict):
    from ple.docfacts import facts as read

    return with_facts({rel: read(rel, digest) for rel, digest in entries.items()})


def test_a_transmittal_flags_only_the_row_it_lists_superseded():
    text = (
        "TRANSMITTAL TR-044\nProject Kestrel Yard. Issued 2031-02-01.\n"
        "1 A-101 Floor plan A 2030-01-01 superseded\n"
        "2 A-102 Roof plan C 2031-01-01 issued for construction\n"
        "3 A-103 Wall sections B 2031-01-01 issued for construction\n"
    )
    r = from_digests(
        {
            "admin/TR-044_Transmittal.pdf": page(text),
            "dwg/A-101_Floor.pdf": page("SHEET A-101 REV A 2030-01-01\nFLOOR PLAN"),
            "dwg/A-102_Roof.pdf": page("SHEET A-102 REV C 2031-01-01\nROOF PLAN"),
            "dwg/A-103_Walls.pdf": page("SHEET A-103 REV B 2031-01-01\nWALL SECTIONS"),
        }
    )
    assert set(r.flagged()) == {"dwg/A-101_Floor.pdf"}


def test_a_statement_marks_only_its_direct_object():
    def stated(text, number="QX-CRIT-09", rev="3", kind="criteria"):
        return Facts(number=number, revision=rev, kind=kind, statements=(Statement("supersedes", "p1", text),))

    base = {
        "crit/QX-CRIT-09_r1.pdf": Facts(number="QX-CRIT-09", revision="1", kind="criteria"),
        "rfi/RFI-022_Response.pdf": Facts(number="RFI-022", kind="correspondence"),
        "dwg/M-501.pdf": drawing("M-501", "B"),
        "dwg/S-201.pdf": drawing("S-201", "C"),
        "dwg/S-301.pdf": drawing("S-301", "A"),
        "dwg/S-302.pdf": drawing("S-302", "A"),
        "dwg/S-401_b.pdf": drawing("S-401", "B"),
        "dwg/S-401_c.dxf": drawing("S-401", "C"),
    }
    own = "Revision 3 supersedes Revision 1 and incorporates the response to RFI-022 and the layout on M-501."
    r = with_facts({**base, "crit/QX-CRIT-09_r3.pdf": stated(own)})
    assert set(r.flagged()) == {"crit/QX-CRIT-09_r1.pdf"}
    for value_level in (
        "This addendum supersedes General Note 5 on S-201.",
        "Superseded values are shown struck through on S-201.",
    ):
        r = with_facts({**base, "add/QX-ADD-2.pdf": stated(value_level, "QX-ADD-2", None, "change")})
        assert "dwg/S-201.pdf" not in r.flagged(), value_level
    r = with_facts(
        {**base, "add/QX-ADD-3.pdf": stated("This bulletin supersedes drawings S-301 and S-302.", "QX-ADD-3")}
    )
    assert {"dwg/S-301.pdf", "dwg/S-302.pdf"} <= set(r.flagged())
    r = with_facts({**base, "add/QX-ADD-4.pdf": stated("This addendum supersedes sheet S-401 rev B.", "QX-ADD-4")})
    assert "dwg/S-401_b.pdf" in r.flagged() and "dwg/S-401_c.dxf" not in r.flagged()


def test_a_revision_listed_current_is_not_flagged_by_a_statement():
    memo = Facts(
        number="QX-MEMO-4",
        kind="correspondence",
        statements=(Statement("supersedes", "p1", "This memo supersedes A-102."),),
    )
    r = with_facts(
        {
            "dwg/A-102_Roof.pdf": drawing("A-102", "C"),
            TR: transmittal(("A-102", "C", "for construction")),
            "memo/QX-MEMO-4.pdf": memo,
        }
    )
    assert "dwg/A-102_Roof.pdf" not in r.flagged()


def test_one_number_in_two_kinds_is_not_one_family():
    r = with_facts(
        {
            "calc/PRJ-9_a.pdf": Facts(number="PRJ-9", revision="2", kind="calculation"),
            "rep/PRJ-9_b.pdf": Facts(number="PRJ-9", revision="0", kind="report"),
        }
    )
    assert r.flagged() == {}


def test_an_unknown_revision_stays_when_another_revision_is_listed_with_any_status():
    sched = "sched/VX-SCH-2_Fixtures.xlsx"
    rows = (("VX-SCH-2", "1", "superseded"), ("VX-SCH-2", "2", None))
    r = with_facts({sched: Facts(number="VX-SCH-2", kind="schedule"), TR: transmittal(*rows)})
    assert sched not in r.flagged()


def test_a_stale_listing_does_not_clear_an_archived_revision():
    later = Facts(
        number="TR-032", kind="change", listings=(Listing("A-101", "C", "", "for construction", "p1", "A-101 C"),)
    )
    r = with_facts(
        {
            "archive/A-101_floor_revB.pdf": drawing("A-101", "B"),
            "dwg/A-101_floor_revC.dxf": drawing("A-101", "C"),
            TR: transmittal(("A-101", "B", "for construction")),
            "admin/TR-032_Transmittal.pdf": later,
        }
    )
    assert "archive/A-101_floor_revB.pdf" in r.flagged()
    assert "dwg/A-101_floor_revC.dxf" not in r.flagged()
