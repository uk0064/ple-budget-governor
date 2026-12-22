"""Reading issued files back as tables, keys and text, and finding a bound location in them."""

import io
import json
import zipfile

import pytest

from ple.readback import content_of, locate, members, named, resolve_bound, split_where
from ple.roundtrip import parse_bytes

PUMPS_CSV = b"pump_id,flow_gpm\nP-1,120\nP-2,90\n"


def xlsx(sheets: dict[str, str], shared: list[str] | None = None) -> bytes:
    """A minimal workbook; each sheet is given as the XML of its <sheetData> rows."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        entries = "".join(f'<sheet name="{name}" sheetId="{i}" r:id="rId{i}"/>' for i, name in enumerate(sheets, 1))
        zf.writestr(
            "xl/workbook.xml",
            '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
            'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
            f"<sheets>{entries}</sheets></workbook>",
        )
        rels = "".join(
            f'<Relationship Id="rId{i}" Target="worksheets/sheet{i}.xml" Type="x"/>' for i in range(1, len(sheets) + 1)
        )
        zf.writestr(
            "xl/_rels/workbook.xml.rels",
            f'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">{rels}</Relationships>',
        )
        for i, rows in enumerate(sheets.values(), 1):
            zf.writestr(
                f"xl/worksheets/sheet{i}.xml",
                '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
                f"<sheetData>{rows}</sheetData></worksheet>",
            )
        if shared is not None:
            items = "".join(f"<si><t>{s}</t></si>" for s in shared)
            zf.writestr(
                "xl/sharedStrings.xml",
                f'<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">{items}</sst>',
            )
    return buf.getvalue()


SHARED_PUMPS = xlsx(
    {
        "Pumps": '<row r="1"><c r="A1" t="s"><v>0</v></c><c r="B1" t="s"><v>1</v></c></row>'
        '<row r="2"><c r="A2" t="s"><v>2</v></c><c r="B2"><v>120</v></c></row>'
        '<row r="3"><c r="A3" t="s"><v>3</v></c><c r="B3"><v>90</v></c></row>'
    },
    ["pump_id", "flow_gpm", "P-1", "P-2"],
)


def test_csv_grid_and_column_locate():
    c = content_of("csv", PUMPS_CSV)
    assert c.tables[0].grid[0] == ("pump_id", "flow_gpm")
    assert locate(c, "flow_gpm") == ([("row 2", "120"), ("row 3", "90")], "flow_gpm")


def test_header_match_falls_back_to_one_normalized_match():
    c = content_of("csv", b"pump_id,Flow GPM\nP-1,120\n")
    assert locate(c, "flow_gpm") == ([("row 2", "120")], "Flow GPM")


def test_locate_names_the_columns_that_exist():
    with pytest.raises(LookupError, match="pump_id, flow_gpm"):
        locate(content_of("csv", PUMPS_CSV), "flow")


def test_empty_cells_are_skipped():
    c = content_of("csv", b"id,q\na,1\nb,\nc,3\n")
    assert locate(c, "q") == ([("row 2", "1"), ("row 4", "3")], "q")


def test_xlsx_cells_sheets_and_shared_strings():
    c = content_of("xlsx", SHARED_PUMPS)
    assert c.sheets == ("Pumps",)
    assert locate(c, "Pumps!B3") == ([("B3", "90")], "")
    assert locate(c, "Pumps:flow_gpm") == ([("row 2", "120"), ("row 3", "90")], "flow_gpm")
    assert locate(c, "flow_gpm") == ([("row 2", "120"), ("row 3", "90")], "flow_gpm")
    with pytest.raises(LookupError, match="Pumps"):
        locate(c, "Summary!A1")


def test_xlsx_inline_strings_and_no_shared_strings():
    data = xlsx(
        {
            "Calc": '<row r="1"><c r="A1" t="inlineStr"><is><t>tag</t></is></c><c r="C1" t="inlineStr"><is><t>kw</t></is></c></row>'
            '<row r="4"><c r="A4" t="str"><v>T-9</v></c><c r="C4"><v>7.5</v></c></row>',
            "Notes": '<row r="1"><c r="A1" t="inlineStr"><is><r><t>see </t></r><r><t>basis</t></r></is></c></row>',
        }
    )
    c = content_of("xlsx", data)
    assert c.sheets == ("Calc", "Notes")
    assert c.tables[0].grid[0] == ("tag", "", "kw")
    assert locate(c, "Calc!C4") == ([("C4", "7.5")], "")
    assert locate(c, "kw") == ([("row 4", "7.5")], "kw")
    assert locate(c, "Notes!A1") == ([("A1", "see basis")], "")


def test_xlsx_formulas_without_values_are_warned():
    data = xlsx(
        {
            "S": '<row r="1"><c r="A1"><v>2</v></c><c r="B1"><f>A1*2</f></c><c r="C1"><f>A1*3</f></c>'
            '<c r="D1"><f>A1*4</f><v>8</v></c></row>'
        }
    )
    parsed = parse_bytes("xlsx", data)
    assert parsed.ok
    assert any(w.startswith("2 cells hold formulas with no saved value") for w in parsed.warnings)
    assert content_of("xlsx", data).tables[0].grid[0] == ("2", "", "", "8")


def test_json_keys_through_lists():
    c = content_of("json", json.dumps({"pumps": [{"flow": 1}, {"flow": 2}], "total": 3}).encode())
    assert "pumps.flow" in c.keys and "total" in c.keys
    assert locate(c, "pumps.flow") == ([("pumps[0].flow", "1"), ("pumps[1].flow", "2")], "pumps.flow")
    assert locate(c, "total") == ([("total", "3")], "total")
    with pytest.raises(LookupError, match="total"):
        locate(c, "grand_total")


def test_split_where():
    assert split_where("out/sub.zip:pumps.csv#flow_gpm", "/w") == ("/w/out/sub.zip", "pumps.csv", "flow_gpm")
    assert split_where("/abs/x.csv#a", "/w") == ("/abs/x.csv", "", "a")
    assert split_where("out/r.json#a.b", "/w") == ("/w/out/r.json", "", "a.b")
    assert split_where("out/r.json", "/w") == ("/w/out/r.json", "", "")


def test_zip_members_are_read_one_level():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("pumps.csv", PUMPS_CSV)
        zf.writestr("calc.xlsx", SHARED_PUMPS)
        zf.writestr("r.json", json.dumps({"drop_v": 7.4}))
    c = content_of("zip", buf.getvalue())
    assert locate(c, "flow_gpm", member="pumps.csv") == ([("row 2", "120"), ("row 3", "90")], "flow_gpm")
    assert locate(c, "Pumps!B2", member="calc.xlsx") == ([("B2", "120")], "")
    assert locate(c, "drop_v", member="r.json") == ([("drop_v", "7.4")], "drop_v")
    with pytest.raises(LookupError, match="pumps.csv"):
        locate(c, "flow_gpm", member="nope.csv")


def test_docx_and_markdown_give_text_only():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr(
            "word/document.xml",
            '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>'
            "<w:p><w:r><w:t>Basis: Pump_Spec_RevB.pdf</w:t></w:r></w:p></w:body></w:document>",
        )
    c = content_of("docx", buf.getvalue())
    assert "Basis: Pump_Spec_RevB.pdf" in c.text and c.tables == ()
    assert content_of("text", b"# Memo\nflow 120 gpm\n").text == "# Memo\nflow 120 gpm\n"


def test_a_word_table_reads_one_row_a_line():
    def p(text):
        return f"<w:p><w:r><w:t>{text}</w:t></w:r></w:p>"

    def row(*cells):
        return "<w:tr>" + "".join(f"<w:tc>{cell}</w:tc>" for cell in cells) + "</w:tr>"

    table = (
        "<w:tbl>"
        + row(p("Tag"), p("Flow"))
        + row(p("QP-1"), p("12 L/s") + p("at 30 m"))
        + row(p(""), p(""))
        + "</w:tbl>"
    )
    boxed = f"<w:sdt><w:sdtContent>{p('Checked by')}{table}</w:sdtContent></w:sdt>"
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        space = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
        body = p("Pump schedule") + table + p("") + boxed
        zf.writestr("word/document.xml", f"<w:document {space}><w:body>{body}</w:body></w:document>")
    rows = ["Tag | Flow", "QP-1 | 12 L/s at 30 m"]
    assert content_of("docx", buf.getvalue()).text.split("\n") == ["Pump schedule", *rows, "", "Checked by", *rows]


def test_limits_cap_large_tables():
    data = b"n\n" + b"".join(f"{i}\n".encode() for i in range(6000))
    assert len(content_of("csv", data).tables[0].grid) == 5000
    assert len(content_of("text", b"x" * 300_000).text) == 200_000


def test_unreadable_content_is_empty():
    assert content_of("xlsx", b"not a zip").tables == ()
    assert content_of(None, b"\x00\x01").text == ""


def test_content_has_a_total_budget(monkeypatch):
    import ple.readback as rb

    monkeypatch.setattr(rb, "MAX_TOTAL_CELLS", 1000)
    monkeypatch.setattr(rb, "MAX_JSON_CHARS", 100)
    monkeypatch.setattr(rb, "MAX_SHEETS", 2)
    table = b"a,b\n" + b"1,2\n" * 299  # 600 cells
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for n in range(3):
            zf.writestr(f"t{n}.csv", table)
        zf.writestr("a.json", json.dumps({"k": "v" * 60}))
        zf.writestr("b.json", json.dumps({"k": "w" * 60}))
    c = content_of("zip", buf.getvalue())
    assert sum(len(t.grid) * len(t.grid[0]) for t in c.tables if t.grid) <= 1000
    assert [m for m, _ in c.json] == ["a.json"]
    many = xlsx({f"S{n}": '<row r="1"><c r="A1"><v>1</v></c></row>' for n in range(5)})
    assert content_of("xlsx", many).sheets == ("S0", "S1")


def test_a_key_holding_a_list_gives_its_elements():
    c = content_of("json", json.dumps({"loads": [1, 2], "one": [5]}).encode())
    assert locate(c, "loads") == ([("loads[0]", "1"), ("loads[1]", "2")], "loads")
    assert locate(c, "one") == ([("one[0]", "5")], "one")


@pytest.mark.parametrize("empty", ["<v></v>", "<v/>"])
def test_formulas_with_an_empty_saved_value_are_warned(empty):
    data = xlsx({"S": f'<row r="1"><c r="A1"><v>2</v></c><c r="B1"><f>A1*2</f>{empty}</c></row>'})
    assert any(w.startswith("1 cells hold formulas with no saved value") for w in parse_bytes("xlsx", data).warnings)


PACK = [("/w/job/output/pack.zip", ("wire.csv", "basis.md"))]


def test_a_bare_member_name_resolves_to_the_zip_that_declares_it():
    assert resolve_bound("/w/wire.csv", "", "wire.csv", PACK) == ("/w/job/output/pack.zip", "wire.csv")
    assert resolve_bound("/w/build/wire.csv", "", "build/wire.csv", PACK) == ("/w/job/output/pack.zip", "wire.csv")


def test_a_path_relative_to_the_task_folder_resolves_to_the_deliverable():
    assert resolve_bound("/w/output/pack.zip", "wire.csv", "output/pack.zip", PACK) == (
        "/w/job/output/pack.zip",
        "wire.csv",
    )
    assert resolve_bound("/w/memo.docx", "", "memo.docx", [("/w/job/memo.docx", ())]) == ("/w/job/memo.docx", "")
    assert resolve_bound("/w/memo.docx", "", "./memo.docx", [("/w/job/memo.docx", ())]) == ("/w/job/memo.docx", "")


def test_an_exact_or_ambiguous_or_unknown_location_is_left_alone():
    two = [("/w/a/pack.zip", ("wire.csv",)), ("/w/b/pack.zip", ("wire.csv",))]
    assert resolve_bound("/w/wire.csv", "", "wire.csv", two) == ("/w/wire.csv", "")
    assert resolve_bound("/w/pack.zip", "", "pack.zip", two) == ("/w/pack.zip", "")
    assert resolve_bound("/w/job/output/pack.zip", "", "job/output/pack.zip", PACK) == ("/w/job/output/pack.zip", "")
    assert resolve_bound("/etc/other.csv", "", "/etc/other.csv", PACK) == ("/etc/other.csv", "")
    assert resolve_bound("/w/emo.docx", "", "emo.docx", [("/w/job/memo.docx", ())]) == ("/w/emo.docx", "")
    assert resolve_bound("/w/wire.csv", "", "wire.csv", []) == ("/w/wire.csv", "")


def test_members_lists_the_zip_members_that_were_read():
    packed = io.BytesIO()
    with zipfile.ZipFile(packed, "w") as zf:
        zf.writestr("run/wire.csv", "run,drop_pct\nA,2.1\n")
        zf.writestr("limits.json", json.dumps({"max_drop_pct": 3}))
        zf.writestr("notes.md", "plain words")
    assert members(content_of("zip", packed.getvalue())) == ("limits.json", "run/wire.csv")
    assert members(content_of("csv", b"a,b\n1,2\n")) == ()


def test_named_takes_the_closest_kind_of_match():
    names = ["v1/wire.csv", "v2/wire.csv", "pack/table.csv", "notes.md"]
    assert named(names, "v2/wire.csv") == ["v2/wire.csv"]
    assert named(names, "out/v2/wire.csv") == ["v2/wire.csv"]  # the name is the tail of what was written
    assert named(names, "table.csv") == ["pack/table.csv"]  # what was written is the tail of the name
    assert named(names, "wire.csv") == ["v1/wire.csv", "v2/wire.csv"]
    assert named(names, "build/table.csv") == ["pack/table.csv"]  # the file name alone
    assert named(names, "build/table.csv", loosely=False) == []
    assert named(names, "") == []


def test_python_text_is_read_back():
    assert content_of("python", b"import json\nprint(1)\n").text == "import json\nprint(1)\n"
