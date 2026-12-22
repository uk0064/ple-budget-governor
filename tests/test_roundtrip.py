import time

from ple import roundtrip
from ple.roundtrip import Parsed, check_issued, format_of, parse_bytes, parse_in_worker
from ple.workers import WorkerResult, Workers
from tests.container import SandboxContainer
from tests.files import make_docx, make_xlsx, make_zip, zeros_zip


def test_format_of_maps_extensions():
    names = [
        "a.ZIP",
        "b.xlsm",
        "c.docx",
        "d.pdf",
        "e.csv",
        "f.json",
        "g.md",
        "h.txt",
        "i.py",
        "j.ifc",
        "k.dxf",
        "l.dwg",
    ]
    assert [format_of(n) for n in names] == [
        "zip", "xlsx", "docx", "pdf", "csv", "json", "text", "text", "python", "ifc", "dxf", None,
    ]  # fmt: skip


def test_empty_file_fails_every_format():
    assert parse_bytes("csv", b"") == Parsed(False, "csv", "empty file")


HEADER_ONLY = "only one row: a header with no data under it"


def test_a_table_with_a_header_and_nothing_under_it_is_named(monkeypatch):
    assert HEADER_ONLY in parse_bytes("csv", b"no,drawing,paragraph\n").warnings
    assert parse_bytes("csv", b"no,drawing,paragraph\nQ1,QX-100,4.2\n").warnings == ()
    assert parse_bytes("csv", b"Prepared for the QX yard\n").warnings == ()  # one cell is a line of text
    monkeypatch.setenv("PLE_OFF", "headeronly")
    assert parse_bytes("csv", b"no,drawing,paragraph\n").warnings == ()


def test_csv_rows_columns_and_ragged_rows():
    p = parse_bytes("csv", b"a,b,c\n1,2,3\n4,5\n")
    assert p.ok
    assert p.summary == "csv: 3 rows, 3 columns"
    assert any("row 3 has 2 fields" in w for w in p.warnings)


def test_placeholder_values_are_warned():
    p = parse_bytes("csv", b"load_kw,notes\nTBD,ok\nNaN,TBD\n")
    assert p.ok
    assert "placeholder values: TBD (2), NaN (1)" in p.warnings


def test_bad_json_and_python_fail():
    assert not parse_bytes("json", b"{not json").ok
    assert not parse_bytes("python", b"def f(:\n").ok


def test_zip_members_are_parsed_by_their_own_format():
    data = make_zip({"calc.csv": b"a\n1\n", "basis.md": b"# Basis\nTBD\n", "bad.json": b"{"})
    p = parse_bytes("zip", data)
    assert not p.ok
    assert "bad.json" in p.summary
    assert any(w.startswith("basis.md: placeholder values") for w in p.warnings)
    assert p.members == ("calc.csv", "basis.md", "bad.json")


def test_zip_with_one_enclosing_folder_is_warned():
    p = parse_bytes("zip", make_zip({"pkg/a.csv": b"a\n1\n", "pkg/b.md": b"x"}))
    assert p.ok
    assert any("inside one folder 'pkg/'" in w for w in p.warnings)


def test_zip_bomb_fails_without_expanding():
    data = zeros_zip("big.txt", 1100 << 20)  # 1.1 GiB of zeros, about 1 MB on disk
    t0 = time.monotonic()
    p = parse_bytes("zip", data)
    assert not p.ok
    assert "expands to" in p.summary
    assert time.monotonic() - t0 < 5


def test_xlsx_sheet_names_and_error_cells():
    p = parse_bytes("xlsx", make_xlsx(sheets=["Inputs", "Results"], error_cell=True))
    assert p.ok
    assert p.summary == "xlsx: sheets Inputs, Results"
    assert any("error values" in w for w in p.warnings)


def test_xlsx_placeholder_strings_are_warned():
    p = parse_bytes("xlsx", make_xlsx(sheets=["S"], shared=["Load", "TBD"]))
    assert any(w.startswith("placeholder values: TBD") for w in p.warnings)


def test_docx_paragraphs_and_placeholders():
    p = parse_bytes("docx", make_docx(["Conclusion", "Lorem ipsum dolor"]))
    assert p.ok
    assert p.summary == "docx: 2 paragraphs"
    assert any("lorem ipsum" in w for w in p.warnings)


def test_format_mismatch_fails():
    assert not parse_bytes("xlsx", b"a,b\n1,2\n").ok
    assert not parse_bytes("docx", make_zip({"a.txt": b"x"})).ok


def test_pdf_ifc_dxf_shapes():
    assert parse_bytes("pdf", b"%PDF-1.7\n...\n%%EOF\n").ok
    assert not parse_bytes("pdf", b"%PDF-1.7\n").ok
    ifc = b"ISO-10303-21;\nHEADER;\nFILE_SCHEMA(('IFC4'));\nENDSEC;\nDATA;\n#1=IFCWALL();\nENDSEC;\nEND-ISO-10303-21;\n"
    assert parse_bytes("ifc", ifc).summary == "ifc: IFC4, 1 entities"
    assert parse_bytes("dxf", b"0\nSECTION\n2\nENTITIES\n0\nENDSEC\n0\nEOF\n").ok
    assert not parse_bytes("dxf", b"0\nSECTION\n2\nENTITIES\n").ok


def test_unknown_format_is_unchecked_not_failed():
    assert parse_bytes(None, b"abc") == Parsed(True, "unknown", "unchecked: 3 bytes")


async def test_check_issued_reads_back_through_a_worker(tmp_path):
    c, w = SandboxContainer(tmp_path), Workers()
    (tmp_path / "a.csv").write_bytes(b"x\n1\n")
    (tmp_path / "d.csv").mkdir()
    (tmp_path / "l.csv").symlink_to(tmp_path / "a.csv")
    assert (await check_issued(c, str(tmp_path / "a.csv"), w)).summary == "csv: 2 rows, 1 columns"
    summaries = [(await check_issued(c, str(tmp_path / n), w)).summary for n in ("d.csv", "l.csv", "no.csv")]
    assert summaries == ["a directory", "a symlink", "missing"]


def test_xml_parts_with_a_dtd_are_refused_before_parsing():
    bomb = (
        '<?xml version="1.0"?><!DOCTYPE sst [<!ENTITY a "aaaaaaaaaa"><!ENTITY b "&a;&a;&a;&a;&a;&a;&a;&a;">]>'
        '<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><si><t>&b;</t></si></sst>'
    )
    data = make_xlsx(sheets=["S"])
    p = parse_bytes("xlsx", make_zip({**_members(data), "xl/sharedStrings.xml": bomb.encode()}))
    assert not p.ok
    assert "DTD" in p.summary


def test_an_xml_part_too_large_to_parse_is_refused_before_it_is_unpacked(monkeypatch):
    import zipfile

    from ple import readback

    monkeypatch.setattr(readback, "MAX_MEMBER_BYTES", 2_000)
    read = []
    real = zipfile.ZipFile.read
    monkeypatch.setattr(
        zipfile.ZipFile, "read", lambda zf, name, *a, **k: read.append(str(name)) or real(zf, name, *a, **k)
    )
    head = b'<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
    big = head + b"<si><t>pad</t></si>" * 500 + b"</sst>"
    packed = make_zip({**_members(make_xlsx(sheets=["S"])), "xl/sharedStrings.xml": big}, zipfile.ZIP_DEFLATED)
    assert len(packed) < 2_000 < len(big)  # small on disk, large once unpacked
    p = parse_bytes("xlsx", packed)
    assert not p.ok
    assert f"xl/sharedStrings.xml unpacks to {len(big)} bytes (more than 2000)" in p.summary
    assert "xl/sharedStrings.xml" not in read
    assert readback.content_of("xlsx", packed).tables == ()


def test_a_document_body_too_large_to_parse_is_refused(monkeypatch):
    import zipfile

    from ple import readback

    monkeypatch.setattr(readback, "MAX_MEMBER_BYTES", 2_000)
    body = b"<w:p><w:r><w:t>pad</w:t></w:r></w:p>" * 500
    doc = b'<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>'
    big = doc + body + b"</w:body></w:document>"
    packed = make_zip({**_members(make_docx(["one"])), "word/document.xml": big}, zipfile.ZIP_DEFLATED)
    p = parse_bytes("docx", packed)
    assert not p.ok
    assert f"word/document.xml unpacks to {len(big)} bytes (more than 2000)" in p.summary


def _members(data):
    import io
    import zipfile

    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        return {n: zf.read(n) for n in zf.namelist()}


class NoWorkers:
    async def call(self, *args, **kwargs):
        raise BlockingIOError("Resource temporarily unavailable")


async def test_worker_start_failure_is_a_failed_parse_not_an_exception():
    p = await parse_in_worker(NoWorkers(), b"a,b\n1,2\n", "csv")
    assert not p.ok
    assert p.summary == "could not be parsed: BlockingIOError: Resource temporarily unavailable"


async def test_check_issued_carries_content_only_when_asked(tmp_path):
    c, w = SandboxContainer(tmp_path), Workers()
    (tmp_path / "a.csv").write_bytes(b"pump_id,flow_gpm\nP-1,120\n")
    assert (await check_issued(c, str(tmp_path / "a.csv"), w)).content is None
    parsed = await check_issued(c, str(tmp_path / "a.csv"), w, content=True)
    assert parsed.content.tables[0].grid == (("pump_id", "flow_gpm"), ("P-1", "120"))


def test_a_failure_that_says_nothing_against_the_file_is_not_judged(monkeypatch):
    latin = "item,note\npump,4 m²\n".encode("cp1252")
    for fmt in ("csv", "text", "dxf", "ifc"):
        assert parse_bytes(fmt, latin).ok is False and parse_bytes(fmt, latin).judged is False, fmt
    for fmt in ("json", "python"):  # formats that are UTF-8 by definition
        assert parse_bytes(fmt, latin).judged is True, fmt
    assert parse_bytes("json", b"{broken").judged is True
    monkeypatch.setattr(roundtrip, "MAX_ZIP_MEMBERS", 1)
    assert parse_bytes("zip", make_zip({"a.txt": b"a", "b.txt": b"b"})).judged is False


def test_a_package_names_the_members_that_do_not_open():
    data = make_zip({"r.json": b"{broken", "a.csv": "4 m²".encode("cp1252"), "b.md": b"", "memo.md": b"fine"})
    parsed = parse_bytes("zip", data)
    assert parsed.ok is False and parsed.judged is True and parsed.broken == ("r.json", "b.md")
    latin = parse_bytes("zip", make_zip({"a.csv": "4 m²".encode("cp1252")}))
    assert latin.ok is False and latin.judged is False and latin.broken == ()


def test_an_empty_package_marker_is_a_whole_python_file():
    assert parse_bytes("python", b"", "solver/__init__.py").ok is True
    assert parse_bytes("zip", make_zip({"solver/__init__.py": b"", "solver/core.py": b"FLOW = 12.9\n"})).ok is True
    assert parse_bytes("python", b"", "solution.py").summary == "empty file"


async def test_an_empty_package_marker_in_a_folder_is_whole_too(tmp_path):
    (tmp_path / "__init__.py").write_bytes(b"")
    assert (await check_issued(SandboxContainer(tmp_path), str(tmp_path / "__init__.py"), Workers())).ok is True


async def test_what_was_not_fetched_or_not_parsed_is_not_judged(tmp_path):
    class Busy:
        async def call(self, *args, **kwargs):
            return WorkerResult(False, error="timed out")

    (tmp_path / "r.json").write_text("{}")
    box = SandboxContainer(tmp_path)
    assert (await check_issued(box, str(tmp_path / "r.json"), Busy())).judged is False
    (tmp_path / "link.json").symlink_to(tmp_path / "r.json")
    assert (await check_issued(box, str(tmp_path / "link.json"), Busy())).judged is False


async def test_the_verdict_comes_back_whole_from_a_worker():
    parsed = await parse_in_worker(Workers(), make_zip({"r.json": b"{broken"}), "zip")
    assert parsed.broken == ("r.json",) and parsed.judged is True
    latin = await parse_in_worker(Workers(), "a,b\n4 m²,1\n".encode("cp1252"), "csv")
    assert latin.ok is False and latin.judged is False
