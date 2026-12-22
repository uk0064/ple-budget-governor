import json
import os
from pathlib import Path

from tests import digest_files as files
from workstation import digest


def run(tmp_path, name: str, data: bytes, **limits):
    path = tmp_path / name
    path.write_bytes(data)
    out = tmp_path / (name + ".json")
    summary = digest.digest_file(str(path), name, str(out), limits)
    return summary, json.loads(out.read_text()), str(path), str(out)


def part(d: dict, pid: str) -> dict:
    return next(p for p in d["parts"] if p["id"] == pid)


def test_pdf_text_per_page(tmp_path):
    summary, d, _, _ = run(tmp_path, "memo.pdf", files.vector_pdf(["Feeder voltage drop", "Ampacity table"]))
    assert summary["format"] == "pdf" and summary["parts"] == 2 and not summary["error"]
    assert [p["id"] for p in d["parts"]] == ["p1", "p2"]
    assert "voltage drop" in part(d, "p1")["text"] and "Ampacity" in part(d, "p2")["text"]
    assert part(d, "p1")["source"] == "vector"
    assert d["quality"]["pages"] == 2 and d["quality"]["pages_read"] == 2


def test_pdf_tables_by_batch(tmp_path):
    rows = [["Tag", "Load", "Amps"], ["P-1", "Pump", "40"], ["F-2", "Fan", "12"]]
    _, d, path, out = run(tmp_path, "schedule.pdf", files.table_pdf(rows))
    assert d["tables"] == []
    result = digest.pdf_tables(path, out, [1])
    assert result == {"tables": 1, "error": ""}
    d = json.loads(Path(out).read_text())
    table = next(t for t in d["tables"] if t["id"] == "p1t1")
    assert table["part"] == "p1" and len(table["rows"]) == 3 and table["rows"][1][0] == "P-1"
    assert d["quality"]["tables_from_pages"] == 1


def test_scanned_page_flagged(tmp_path):
    _, d, _, _ = run(tmp_path, "scan.pdf", files.image_only_pdf(["PUMP P-101"]))
    assert d["quality"]["scanned"] == ["p1"]
    assert part(d, "p1")["source"] == "none"


def test_scale_note_captured(tmp_path):
    page = 'FLOOR PLAN LEVEL 2\nSCALE: 1/8" = 1\'-0"\nSHEET E-201'
    _, d, _, _ = run(tmp_path, "e201.pdf", files.vector_pdf([page]))
    assert any("1/8" in note for note in d["quality"]["scale_notes"])


def test_docx_paragraphs_and_table(tmp_path):
    data = files.docx_with_table(["Basis of design.", "Closing remark."], [["Item", "Value"], ["Slab", "200 mm"]])
    _, d, _, _ = run(tmp_path, "basis.docx", data)
    text = " ".join(p["text"] for p in d["parts"])
    assert text.index("Basis of design") < text.index("Slab") < text.index("Closing remark")
    assert d["tables"][0]["id"] == "t1" and d["tables"][0]["rows"][1] == ["Slab", "200 mm"]


def test_xlsx_sheets_as_parts_and_tables(tmp_path):
    data = files.xlsx_sheets({"Loads": [["Tag", "kW"], ["P-1", 15]], "Notes": [["see spec"]]})
    _, d, _, _ = run(tmp_path, "loads.xlsx", data)
    assert [p["id"] for p in d["parts"]] == ["Loads", "Notes"]
    loads = next(t for t in d["tables"] if t["id"] == "Loads")
    assert loads["rows"] == [["Tag", "kW"], ["P-1", "15"]]
    assert "P-1\t15" in part(d, "Loads")["text"]


def test_csv_table_and_text(tmp_path):
    _, d, _, _ = run(tmp_path, "cp.csv", b"azimuth,cp\n0,0.8\n90,-0.5\n")
    assert d["format"] == "csv"
    assert d["tables"][0]["rows"][2] == ["90", "-0.5"]
    assert "azimuth" in d["parts"][0]["text"]


def test_text_chunks(tmp_path):
    body = ("Clause 4.2 requires a maximum voltage drop of three percent. " * 120).encode()
    _, d, _, _ = run(tmp_path, "spec.txt", body)
    assert len(d["parts"]) >= 2 and d["parts"][0]["id"] == "t1"
    assert all(len(p["text"]) <= 3_500 for p in d["parts"])


def test_zip_members_digested(tmp_path):
    inner = files.docx_with_table(["Inner memo."], [["a", "b"]])
    _, d, _, _ = run(tmp_path, "bundle.zip", files.zip_of({"inner.docx": inner, "notes.txt": b"loose note"}))
    ids = [p["id"] for p in d["parts"]]
    assert "m:inner.docx/s1" in ids and "m:notes.txt/t1" in ids
    assert any(t["id"] == "m:inner.docx/t1" for t in d["tables"])


def test_corrupt_files_give_error_digests(tmp_path):
    valid = files.vector_pdf(["Some text that is long enough"])
    cases = {
        "junk.pdf": os.urandom(4000),
        "notzip.xlsx": b"plain text, not a workbook",
        "cut.pdf": valid[: len(valid) // 3],
        "bad.docx": b"PK\x03\x04 broken",
    }
    for name, data in cases.items():
        summary, d, _, _ = run(tmp_path, name, data)
        assert summary["error"], name
        assert d["error"] == summary["error"]


def test_page_cap(tmp_path):
    _, d, _, _ = run(tmp_path, "long.pdf", files.vector_pdf([f"page {n} text" for n in range(1, 6)]), max_pages=3)
    assert d["quality"]["pages"] == 5 and d["quality"]["pages_read"] == 3
    assert len(d["parts"]) == 3
    assert any("3 of 5" in note for note in d["quality"]["notes"])


def test_unknown_format(tmp_path):
    summary, d, _, _ = run(tmp_path, "model.rvt", b"\x00\x01binary")
    assert summary["format"] == "other" and d["parts"] == [] and not summary["error"]
    assert digest.format_of("A.PDF") == "pdf" and digest.format_of("x.rvt") == "other"


def test_text_cap_notes_the_rest(tmp_path):
    data = ("word " * 20 + "\n").encode() * 1000
    _, d, _, _ = run(tmp_path, "log.txt", data, max_text_chars=10_000)
    assert sum(len(p["text"]) for p in d["parts"]) <= 10_000
    assert any("not read" in n for n in d["quality"]["notes"])


def test_long_part_split_not_cut(tmp_path):
    rows = [["Tag", "Description"]] + [[f"T-{n}", "pump with a long description " * 2] for n in range(500)]
    _, d, _, _ = run(tmp_path, "list.xlsx", files.xlsx_sheets({"Loads": rows}))
    ids = [p["id"] for p in d["parts"]]
    assert ids[0] == "Loads" and "Loads~2" in ids
    assert all(len(p["text"]) <= digest.LIMITS["max_part_chars"] for p in d["parts"])
    assert "T-499" in "".join(p["text"] for p in d["parts"])


def test_csv_table_cut_records_total(tmp_path):
    data = "\n".join(["tag,kw"] + [f"P-{n},{n}" for n in range(49)]).encode()
    _, d, _, _ = run(tmp_path, "loads.csv", data, max_rows=10)
    table = d["tables"][0]
    assert len(table["rows"]) == 10 and table["cut"] and table["rows_total"] == 50


def test_pdf_tables_marks_only_pages_done(tmp_path):
    rows = [["Tag", "Load", "Amps"], ["P-1", "Pump", "40"]]
    run(tmp_path, "s.pdf", files.table_pdf(rows))
    out = str(tmp_path / "s.pdf.json")
    assert digest.pdf_tables(str(tmp_path / "s.pdf"), out, [1], {"table_seconds": -1}) == {"tables": 0, "error": ""}
    assert digest.read(out)["quality"]["table_pages_done"] == []


def test_ocr_pages_saves_each_page(tmp_path, monkeypatch):
    from workstation import ocr

    path = tmp_path / "scan.pdf"
    path.write_bytes(files.image_only_pdf(["PUMP P-101"] * 2))
    out = str(tmp_path / "scan.json")
    digest.digest_file(str(path), "scan.pdf", out)
    real, calls = ocr.ocr_png, []

    def second_call_dies(png):
        calls.append(1)
        if len(calls) == 2:
            raise SystemExit("killed")
        return real(png)

    monkeypatch.setattr(ocr, "ocr_png", second_call_dies)
    try:
        digest.ocr_pages(str(path), [1, 2], out)
    except SystemExit:
        pass
    d = digest.read(out)
    assert d["quality"]["ocr"] == ["p1"] and d["parts"][0]["source"] == "ocr"


def test_ocr_pages_skips_pages_already_read(tmp_path, monkeypatch):
    from workstation import ocr

    path = tmp_path / "scan.pdf"
    path.write_bytes(files.image_only_pdf(["PUMP P-101"] * 2))
    out = str(tmp_path / "scan.json")
    digest.digest_file(str(path), "scan.pdf", out)
    digest.ocr_pages(str(path), [1], out)
    real, calls = ocr.ocr_png, []
    monkeypatch.setattr(ocr, "ocr_png", lambda png: calls.append(1) or real(png))
    assert digest.ocr_pages(str(path), [1, 2], out)["ocr"] == ["p1", "p2"]
    assert len(calls) == 1
