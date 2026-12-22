import pytest

from ple.docfacts import facts, ref_key, refs, scale_ratio


def dg(fmt: str, parts: list[tuple[str, str]], tables=(), **quality) -> dict:
    return {
        "format": fmt,
        "parts": [{"id": pid, "title": pid, "text": text, "source": "vector"} for pid, text in parts],
        "tables": [{"id": tid, "part": part, "rows": rows} for tid, part, rows in tables],
        "quality": {"notes": [], "scale_notes": [], **quality},
        "error": "",
    }


def test_title_line_gives_number_revision_date():
    text = (
        "GENERAL NOTE 2: VERIFY CLEARANCES AT THE TRAY. [E-ANNO @ 0,10]\n"
        "SHEET E-210    REV D    2031-02-11 [E-ANNO @ -58,-54]\n"
    )
    f = facts("drawings/E-210_Lighting_Plan_RevD.dxf", dg("dxf", [("summary1", "DXF drawing"), ("text1", text)]))
    assert (f.number, f.revision, f.date, f.kind) == ("E-210", "D", "2031-02-11", "drawing")
    assert f.sheets == ("E-210",)


HEADER = (
    "QX-CRIT-07 Mechanical Criteria Rev 3 page 1\n"
    "Harbor Point Campus, Hall 4 · Wexford Engineering · Revision 3, 9 March 2031 · issued for construction ·\n"
    "supersedes Revision 1 of 2 May 2029\n"
    "Revision 1 of this criteria took the chilled water supply at 7 C; that value was superseded when the\n"
    "plant study closed.\n"
    "1. Purpose\n"
)


def test_header_line_gives_revision_status_and_date():
    f = facts("criteria/QX-CRIT-07_Mechanical_Criteria_Rev3.pdf", dg("pdf", [("p1", HEADER), ("p2", "2. Loads")]))
    assert (f.number, f.revision, f.date, f.status, f.kind) == (
        "QX-CRIT-07",
        "3",
        "2031-03-09",
        "for construction",
        "criteria",
    )
    assert [s.kind for s in f.statements] == ["supersedes", "supersedes"]
    assert "supersedes Revision 1 of 2 May 2029" in f.statements[0].text and f.statements[0].part == "p1"


def test_a_document_that_supersedes_another_stays_current():
    f = facts("criteria/QX-CRIT-07_Mechanical_Criteria_Rev3.pdf", dg("pdf", [("p1", HEADER)]))
    assert f.status != "superseded"


def test_stamp_line_marks_superseded():
    text = "QX-CRIT-07 Mechanical Criteria Rev 1 page 1\nSUPERSEDED - ARCHIVE ONLY\nRevision 1, 2 May 2029\n"
    f = facts("archive/QX-CRIT-07_Rev1.pdf", dg("pdf", [("p1", text)]))
    assert (f.status, f.revision) == ("superseded", "1")
    assert "p1" in f.evidence["status"]


TRANSMITTAL = (
    "Document Transmittal TR-031\n"
    "The documents below are issued for the lighting package.\n"
    "item document revision date status\n"
    "6 E-200 Power Plan B 2030-11-02 issued for construction\n"
    "7 E-210 Lighting Plan C 2030-04-01 superseded - archive only\n"
    "8 VX-SCH-2 Fixture Schedule 2030-02 2030-02-14 for information; superseded by the fixture model\n"
)


def test_transmittal_rows_from_text():
    f = facts("admin/TR-031_Document_Transmittal.pdf", dg("pdf", [("p1", TRANSMITTAL)]))
    assert f.kind == "change"
    rows = {(x.number, x.revision, x.date, x.status) for x in f.listings}
    assert rows == {
        ("E-200", "B", "2030-11-02", "for construction"),
        ("E-210", "C", "2030-04-01", "superseded"),
        ("VX-SCH-2", "2030-02", "2030-02-14", "superseded"),
    }


def test_transmittal_rows_from_a_table():
    rows = [
        ["Item", "Document", "Rev", "Date", "Status"],
        ["1", "M-301 Plant Room Plan", "2", "2031-01-05", "For Review"],
        ["2", "M-302", "", "", "Void"],
    ]
    f = facts(
        "admin/Drawing_Register_TR-040.pdf", dg("pdf", [("p1", "Drawing Register TR-040\n")], [("p1t1", "p1", rows)])
    )
    assert {(x.number, x.revision, x.status) for x in f.listings} == {
        ("M-301", "2", "for review"),
        ("M-302", None, "void"),
    }


def test_listings_only_in_change_documents():
    f = facts("spec/QX-SPEC-1.pdf", dg("pdf", [("p1", "SECTION 23 05 00\n" + TRANSMITTAL.split("\n", 2)[2])]))
    assert f.listings == ()


def test_precedence_clause_is_kept():
    text = (
        "SECTION 01 10 00 SUMMARY\n1.4 ORDER OF PRECEDENCE\nIn the event of a conflict between the documents, the"
        " order of precedence is: addenda, these specifications, the drawings.\n"
    )
    f = facts("spec/01_10_00_Summary.pdf", dg("pdf", [("p1", "Project Manual\n"), ("p2", text)]))
    clauses = [s for s in f.statements if s.kind == "precedence"]
    assert clauses and clauses[0].part == "p2" and "addenda, these specifications, the drawings" in clauses[0].text


@pytest.mark.parametrize(
    ("rel", "fmt", "text", "kind"),
    [
        ("a/Addendum_02.pdf", "pdf", "ADDENDUM NO. 2\nThis addendum modifies the bid documents.\n", "change"),
        ("a/RFI-014_Response.pdf", "pdf", "REQUEST FOR INFORMATION 014\nResponse:\n", "change"),
        ("a/spec_26_05_19.pdf", "pdf", "SECTION 26 05 19\nLOW-VOLTAGE CONDUCTORS\nPART 1 - GENERAL\n", "specification"),
        (
            "a/mail.txt",
            "text",
            "From: Dana Weir\nTo: Hall 4 team\nSubject: chiller lead time\n\nHello,\n",
            "correspondence",
        ),
        ("a/plan.dxf", "dxf", "DXF drawing", "drawing"),
        ("a/hall.ifc", "ifc", "IFC model", "model"),
        ("a/loads.xlsx", "xlsx", "Tag\tkW\n", "schedule"),
        ("a/Basis_of_Design.docx", "docx", "Owner's Basis of Design, Hall 4. Revision 2, 1 June 2031.\n", "criteria"),
        ("a/Pump_Sizing_Calculation.pdf", "pdf", "PUMP SIZING CALCULATION\nInputs\n", "calculation"),
        ("a/Soil_Report.pdf", "pdf", "GEOTECHNICAL INVESTIGATION REPORT\n", "report"),
        ("lib/UFC_9-100-01_Roofing_2031_Change4.pdf", "pdf", "UNIFIED CRITERIA\nChange 4\n", "standard"),
        ("a/ASCE_7-41_Wind_Change_2.pdf", "pdf", "Minimum loads\n", "standard"),
        ("codes/Fan_Handbook_Change_3.pdf", "pdf", "Revision summary sheet\n", "standard"),
        ("references/Chiller_Guide.pdf", "pdf", "Selection guide\n", "standard"),
        ("a/Change_Order_07.pdf", "pdf", "CHANGE ORDER 7\n", "change"),
    ],
)
def test_kind_from_content_and_format(rel, fmt, text, kind):
    pid = "s1" if fmt == "docx" else "summary1" if fmt in ("dxf", "ifc") else "t1" if fmt == "text" else "p1"
    assert facts(rel, dg(fmt, [(pid, text)])).kind == kind


def test_pages_stated():
    assert facts("d/x.pdf", dg("pdf", [("p1", "Hall 4 load study\nSheet 3 of 12\n")])).pages_stated == 12
    assert facts("d/y.pdf", dg("pdf", [("p1", "Memo, page 1 of 4\n")])).pages_stated == 4
    assert facts("d/z.pdf", dg("pdf", [("p1", "Memo\n")])).pages_stated is None


@pytest.mark.parametrize(
    ("note", "ratio"),
    [
        ('p1: SCALE: 1/4" = 1\'-0"', 48),
        ("p2: SCALE 3/32” = 1’-0”", 128),
        ("p3: 1:100", 100),
        ("p4: SCALE: 1\" = 20'", 240),
        ("p5: SCALE: NTS", None),
    ],
)
def test_scale_ratio(note, ratio):
    assert scale_ratio(note) == ratio


def test_name_number_when_content_has_none():
    f = facts("project/HX-PS-04_Pump_Schedule.xlsx", dg("xlsx", [("Pumps", "Tag\tFlow\nP-1\t40\n")]))
    assert f.number == "HX-PS-04" and f.evidence["number"] == "file name"


def test_multi_page_drawing_set_defines_each_sheet():
    pages = [(f"p{n}", f"Plan notes\nSHEET M-30{n}    REV A    2031-01-0{n}\n") for n in (1, 2, 3)]
    assert facts("dwg/Mech_Set.pdf", dg("pdf", pages)).sheets == ("M-301", "M-302", "M-303")


def test_body_reference_to_a_sheet_defines_nothing():
    text = "SECTION 26 24 16\nPANELBOARDS\nPART 1 - GENERAL\nProvide the panels as shown on Sheet E-101.\n"
    f = facts("spec/26_24_16_Panelboards.pdf", dg("pdf", [("p1", text)]))
    assert f.sheets == () and f.kind == "specification" and f.number != "E-101"


def test_title_block_revision_beats_a_note_that_names_another():
    text = (
        "NOTE 1: THE STAIR CORE WAS MOVED BY REVISION B AND IS NOT ON REVISION A. [A-ANNO @ 0,9]\n"
        "SHEET A-140    REV C    2031-05-02 [A-ANNO @ -58,-54]\n"
    )
    f = facts("dwg/A-140_Core_Plan_RevC.dxf", dg("dxf", [("summary1", "DXF drawing"), ("text1", text)]))
    assert (f.revision, f.date) == ("C", "2031-05-02")


@pytest.mark.parametrize(
    "text",
    [
        "QX-CRIT-07 Mechanical Criteria Rev 1 (SUPERSEDED) page 1\nRevision 1, 2 May 2029\n",
        "QX-CRIT-07 Mechanical Criteria Rev 1 page 1\nSUPERSEDED BY REVISION 3 OF 9 MARCH 2031\n",
    ],
)
def test_superseded_stamps_in_title_lines(text):
    assert facts("archive/QX-CRIT-07_Rev1.pdf", dg("pdf", [("p1", text)])).status == "superseded"


def test_a_lower_case_sentence_is_not_a_stamp():
    text = "QX-CRIT-07 Mechanical Criteria Rev 3 page 1\nthe 2029 values were\nsuperseded by the plant study.\n"
    assert facts("c/QX-CRIT-07_Rev3.pdf", dg("pdf", [("p1", text)])).status is None


def test_date_split_across_header_lines():
    text = "QX-CRIT-07 Mechanical Criteria Rev 3 page 1\nHall 4 · Revision 3, 9\nMarch 2031 · supersedes Revision 1\n"
    assert facts("c/QX-CRIT-07_Rev3.pdf", dg("pdf", [("p1", text)])).date == "2031-03-09"


def test_cancels_in_a_calculation_is_not_a_statement():
    text = "Notes\nThe two suction forces act on opposite faces and cancels in the net force on the frame.\n"
    assert facts("c/frame_note.pdf", dg("pdf", [("p1", text)])).statements == ()


def test_spec_in_the_name_is_a_specification():
    f = facts("admin/Spec_01_45_00_Quality_Control.pdf", dg("pdf", [("p1", "Quality control procedures\n")]))
    assert f.kind == "specification"


PLAN = (
    "SHEET A-201    REV B    2031-01-02\n"
    "SEE DETAIL 3/S-501 FOR THE PARAPET.\n"
    "AHU-1 AND AHU-2 ON GRID C; AHU-1 SERVES HALL 4.\n"
    "Ducts per SECTION 23 05 13; see sheet M-401.\n"
)


def test_refs_roles():
    found = {(r.ident, r.role): r for r in refs(dg("pdf", [("p1", PLAN)]))}
    assert found["A-201", "defines"].part == "p1"
    assert "3/S-501" in found["S-501", "callout"].context
    assert ("M-401", "callout") in found
    assert found["AHU-1", "mentions"].count == 2 and found["AHU-2", "mentions"].count == 1
    assert ("grid C", "mentions") in found and ("23 05 13", "mentions") in found
    assert ("S-501", "mentions") not in found and ("A-201", "mentions") not in found


def test_refs_are_capped_per_file():
    text = "\n".join(f"Pump P-{n} on the skid." for n in range(50))
    found = refs(dg("pdf", [("p1", text)]), limit=10)
    assert len([r for r in found if r.role != "cut"]) == 10
    assert [(r.role, r.count) for r in found if r.role == "cut"] == [("cut", 40)]


def test_drawing_index_rows_are_listed():
    text = "COVER SHEET\nDRAWING INDEX\nA-101 ROOF PLAN\nA-102 FLOOR PLAN\nS-201 FRAMING PLAN\n"
    listed = {r.ident for r in refs(dg("pdf", [("p1", text)])) if r.role == "listed"}
    assert listed == {"A-101", "A-102", "S-201"}


def test_dxf_text_context_keeps_the_layer():
    text = "LP-2A [E-PANEL @ 10,20]\nSHEET E-101    REV A    2031-01-01 [G-TBLK @ -5,-5]\n"
    found = {(r.ident, r.role): r for r in refs(dg("dxf", [("summary1", "DXF drawing"), ("text1", text)]))}
    assert found["LP-2A", "mentions"].context == "LP-2A [E-PANEL @ 10,20]"


def test_ref_key_ignores_case_hyphens_and_dots():
    assert ref_key("S-501") == ref_key("s501") == ref_key("S.501")
    assert ref_key("grid C") == ref_key("Grid c")


def test_table_rows_that_hold_an_identifier():
    rows = [["Tag", "kW", "Area"], ["AHU-1", "15", "Hall 4"], ["AHU-2", "9", "Hall 5"], ["AHU-1A", "4", "AHU-1 spare"]]
    found = {
        (r.ident, r.part, r.role): r for r in refs(dg("xlsx", [("Units", "x")], tables=[("Units", "Units", rows)]))
    }
    assert found["AHU-1", "Units row 2", "row"].context == "AHU-1 | 15 | Hall 4"
    assert found["AHU-1", "Units row 4", "row"].context == "AHU-1A | 4 | AHU-1 spare"
    assert ("AHU-1A", "Units row 4", "row") in found and not any(k[0] == "Tag" for k in found)


def test_spec_sections_are_divisions_00_to_49():
    found = {r.ident for r in refs(dg("pdf", [("p1", "Per 26 05 19 and 03 30 00.\nCp 65 65 65 at 0 deg.")]))}
    assert {"26 05 19", "03 30 00"} <= found and "65 65 65" not in found


def test_grid_words_are_not_grid_lines():
    found = {r.ident for r in refs(dg("pdf", [("p1", "BRACE AT GRID B. GRID IN THE NORTH BAY. GRIDS 3 AND 4.")]))}
    assert {"grid B", "grid 3", "grid 4"} <= found and "grid IN" not in found


# Document status is read from title lines and stamps only, never from table cells or drawing labels.


def test_a_void_label_on_a_plan_is_not_a_status():
    text = (
        "VOID [S-ANNO @ 40,12]\nSLAB OPENING [S-ANNO @ 40,14]\nSHEET S-101 REV C 2031-03-01 [S-TTLB @ 90,4]\n"
        "ISSUED FOR CONSTRUCTION [S-TTLB @ 90,2]\n"
    )
    f = facts("dwg/S-101_Slab.dxf", dg("dxf", [("text1", text)]))
    assert f.status == "for construction"


def test_a_void_stamp_still_counts():
    f = facts("dwg/S-102_Slab.pdf", dg("pdf", [("p1", "SHEET S-102 REV B\nVOID - DO NOT USE\nSLAB PLAN")]))
    assert f.status == "void"


def test_table_cells_are_not_the_documents_own_status():
    text = "QX-BOD-02 Basis of Design Rev 1\nReference | Rev | Status\nGX-CRIT-01 | 0 | Superseded\n1. Scope"
    assert facts("bod/QX-BOD-02_Basis_of_Design.docx", dg("docx", [("s1", text)])).status is None
    rows = "TRANSMITTAL TR-050\nNo. | Document | Rev | Status\n1 | A-101 | A | superseded - archive only"
    assert facts("admin/TR-050_Transmittal.docx", dg("docx", [("s1", rows)])).status is None


def test_a_revision_block_row_is_not_the_documents_own_status():
    text = "SHEET M-201 REV 1 2030-06-01 [T @ 1,1]\n0 2029-05-01 ISSUED FOR REVIEW (SUPERSEDED) [T @ 1,2]\n"
    assert facts("dwg/M-201_Plan.dxf", dg("dxf", [("text1", text)])).status != "superseded"


# A listing's status is a past participle; "supersedes rev C" says what the row's own revision replaces.


def test_listing_status_reads_past_participles():
    text = (
        "TRANSMITTAL TR-061\n"
        "1 E-210 Lighting Plan D 2031-04-01 issued for construction, supersedes rev C\n"
        "2 E-211 Power Plan B 2031-04-01 Current\n"
        "3 E-212 Panel Schedules A 2031-04-01 IFC\n"
        "4 E-213 One-line C 2031-04-01 Issued\n"
        "5 E-214 Risers A 2030-01-01 superseded\n"
    )
    f = facts("admin/TR-061_Transmittal.pdf", dg("pdf", [("p1", text)]))
    assert {x.number: x.status for x in f.listings} == {
        "E-210": "for construction",
        "E-211": "current",
        "E-212": "for construction",
        "E-213": "current",
        "E-214": "superseded",
    }
    remarks = [["Drawing", "Rev", "Remarks"], ["E-220", "D", "Supersedes Rev C"]]
    f = facts("admin/TR-062_Transmittal.pdf", dg("pdf", [("p1", "TRANSMITTAL")], tables=[("t1", "p1", remarks)]))
    assert [(x.number, x.revision, x.status) for x in f.listings] == [("E-220", "D", None)]


def test_transmittal_table_with_item_numbers():
    rows = [
        ["No.", "Document", "Title", "Rev", "Date", "Status"],
        ["1", "A-101", "Floor plan", "A", "2030-01-01", "superseded"],
        ["2", "A-102", "Roof plan", "C", "2031-01-01", "issued for construction"],
    ]
    f = facts("admin/TR-070_Transmittal.docx", dg("docx", [("s1", "TRANSMITTAL TR-070")], tables=[("t1", "s1", rows)]))
    assert [(x.number, x.revision, x.status) for x in f.listings] == [
        ("A-101", "A", "superseded"),
        ("A-102", "C", "for construction"),
    ]


def test_transmittal_rows_are_not_statements():
    text = (
        "TRANSMITTAL TR-044\nProject Kestrel Yard. Issued 2031-02-01.\n"
        "1 A-101 Floor plan A 2030-01-01 superseded\n"
        "2 A-102 Roof plan C 2031-01-01 issued for construction\n"
    )
    f = facts("admin/TR-044_Transmittal.pdf", dg("pdf", [("p1", text)]))
    assert [s for s in f.statements if s.kind == "supersedes"] == []
    assert len(f.listings) == 2


def test_revision_header_words_are_not_revisions():
    text = "REVISIONS [T @ 0,0]\nREV NO [T @ 0,1]\nREV BY [T @ 0,2]\nREV. NO. [T @ 0,3]\nSHEET S-301 [T @ 9,9]\nREV B [T @ 9,8]\n"
    assert facts("old/S-301_framing_old.dxf", dg("dxf", [("text1", text)])).revision == "B"


def test_number_comes_from_the_name_before_the_first_line():
    calc = facts("calc/calc_package.pdf", dg("pdf", [("p1", "PRJ-118 Calculation Package Revision 2\n1. Loads")]))
    assert calc.number is None
    named = facts("calc/PRJ-118-C2_calc.pdf", dg("pdf", [("p1", "PRJ-118-C2 Calculation Package Rev 2")]))
    assert named.number == "PRJ-118-C2"
    plan = facts("dwg/M-101_Plan.dxf", dg("dxf", [("text1", "AHU-1 [T @ 1,1]\nMECHANICAL PLAN [T @ 5,5]")]))
    assert plan.number == "M-101"


def test_refs_cap_keeps_definitions_and_records_the_cut():
    parts = [(f"p{n}", f"SHEET M-{n:03d}\n" + " ".join(f"AHU-{n}{k:02d}" for k in range(10))) for n in range(1, 31)]
    found = refs(dg("pdf", parts), limit=50)
    assert {r.ident for r in found if r.role == "defines"} == {f"M-{n:03d}" for n in range(1, 31)}
    cut = [r for r in found if r.role == "cut"]
    assert len(cut) == 1 and cut[0].part == "p6" and cut[0].count == 250
