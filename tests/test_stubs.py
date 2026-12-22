"""Intake stubs: a valid empty file at each graded path, counted as missing until the model replaces it."""

from ple import guard
from tests.test_orchestrator import run

NAMES = ("a.csv", "b.json", "qx-memo.md", "run.py", "plot.png")


def instruction(out):
    return "Size the QX feeders and write " + ", ".join(f"`{out / n}`" for n in NAMES) + "."


async def test_intake_puts_a_stub_at_each_graded_path(tmp_path):
    out, seen = tmp_path / "output", {}

    async def solve(session):
        seen["note"] = guard.container_note(session)
        seen["missing"] = await guard.missing_deliverables(session)
        seen["stamps"] = await guard.stamps(session)

    result = await run(tmp_path, solve, instruction(out))
    assert f"ple: stub: 0 {out / 'a.csv'}" in result.logs and f"ple: stub: 3 {out / 'b.json'}" in result.logs
    assert (out / "a.csv").read_bytes() == b""
    assert (out / "b.json").read_text().strip() == "{}"
    assert (out / "qx-memo.md").read_text().startswith("# Qx memo")
    assert (out / "run.py").read_text().startswith('"""')
    assert not (out / "plot.png").exists()  # no stub for a format without an empty form
    assert "placeholder" in seen["note"] and str(out / "b.json") in seen["note"]
    assert sorted(seen["missing"]) == sorted(str(out / n) for n in NAMES)
    assert seen["stamps"] == {}


async def test_a_stub_is_not_a_first_version(tmp_path):
    out, seen = tmp_path / "output", {}

    async def solve(session):
        (out / "a.csv").write_text("feeder,amps\nF1,40\n")
        offer = await guard.desk_for(session).offer(str(out / "b.json"), b'{"feeder": ')
        seen["issued"] = offer.issued
        seen["first"] = await guard.first_versions(session)
        seen["note"] = await guard.check_note(session, coverage=False) or ""

    await run(tmp_path, solve, instruction(out))
    written, missing = seen["first"]
    assert sorted(written) == [str(out / "a.csv"), str(out / "b.json")]
    assert str(out / "qx-memo.md") in missing and str(out / "run.py") in missing
    assert seen["issued"]  # a first draft replaces the stub even though it does not parse
    assert f"{out / 'qx-memo.md'}: missing" in seen["note"]


async def test_stubs_off(tmp_path, monkeypatch):
    monkeypatch.setenv("PLE_OFF", "stubs")
    out, seen = tmp_path / "output", {}

    async def solve(session):
        seen["note"] = guard.container_note(session)

    await run(tmp_path, solve, instruction(out))
    assert not any((out / n).exists() for n in NAMES) and "placeholder" not in seen["note"]


BINARY = ("sizing.xlsx", "qx-report.docx", "sheet.pdf", "model.ifc", "package.zip", "layout.dxf")


def opens(path):
    """Opens `path` with the library a grader would use; raises when it does not parse."""
    ext = path.suffix
    if ext == ".xlsx":
        import openpyxl

        return openpyxl.load_workbook(path).sheetnames
    if ext == ".docx":
        import docx

        return [p.text for p in docx.Document(path).paragraphs]
    if ext == ".pdf":
        import pypdfium2

        return len(pypdfium2.PdfDocument(path))
    if ext == ".ifc":
        import ifcopenshell

        return [p.Name for p in ifcopenshell.open(str(path)).by_type("IfcProject")]
    if ext == ".zip":
        import zipfile

        return zipfile.ZipFile(path).namelist()
    import ezdxf

    return len(ezdxf.readfile(path).modelspace())


async def test_every_format_gets_a_stub_that_parses(tmp_path):
    out, seen = tmp_path / "output", {}
    folder = out / "sheets"

    async def solve(session):
        seen["missing"] = await guard.missing_deliverables(session)

    text = "Write " + ", ".join(f"`{out / n}`" for n in BINARY) + f", and put the QX sheets in the folder `{folder}/`."
    await run(tmp_path, solve, text)
    assert {n: opens(out / n) for n in BINARY} == {
        "sizing.xlsx": ["Sheet1"],
        "qx-report.docx": ["Qx report"],
        "sheet.pdf": 1,
        "model.ifc": ["Model"],
        "package.zip": [],
        "layout.dxf": 0,
    }
    assert folder.is_dir() and not any(folder.iterdir())
    assert sorted(seen["missing"]) == sorted([*(str(out / n) for n in BINARY), str(folder)])


async def test_binary_stubs_off(tmp_path, monkeypatch):
    monkeypatch.setenv("PLE_OFF", "allstubs")
    out = tmp_path / "output"
    await run(tmp_path, lambda session: _nothing(), "Write " + ", ".join(f"`{out / n}`" for n in BINARY) + ".")
    assert not any((out / n).exists() for n in BINARY)


async def _nothing():
    return None
