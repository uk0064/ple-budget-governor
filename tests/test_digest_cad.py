import json
import shutil
import subprocess
from pathlib import Path

import pytest

from tests import digest_files as files
from workstation import digest

REPO = Path(__file__).resolve().parent.parent


def run(tmp_path, name: str, data: bytes | None = None, **limits):
    path = tmp_path / name
    if data is not None:
        path.write_bytes(data)
    out = tmp_path / (name + ".json")
    summary = digest.digest_file(str(path), name, str(out), limits)
    return summary, json.loads(out.read_text()), str(path), str(out)


def text_of(d: dict, prefix: str) -> str:
    return "\n".join(p["text"] for p in d["parts"] if p["id"].startswith(prefix))


def dxf_drawing(path: Path) -> None:
    import ezdxf

    doc = ezdxf.new()
    doc.header["$INSUNITS"] = 1
    for name in ("RECEPT", "LIGHT"):
        doc.blocks.new(name=name).add_circle((0, 0), 1)
    msp = doc.modelspace()
    for x in range(3):
        msp.add_blockref("RECEPT", (x * 10, 5), dxfattribs={"layer": "E-POWER"})
    msp.add_blockref("LIGHT", (50, 50), dxfattribs={"layer": "E-LITE"})
    msp.add_text("PANEL LP-2A", dxfattribs={"layer": "E-ANNO"}).set_placement((12, 3))
    msp.add_mtext("FEEDER 4#4/0 CU", dxfattribs={"layer": "E-ANNO"}).set_location((20, 20))
    msp.add_linear_dim(base=(0, 2), p1=(0, 0), p2=(36, 0)).render()
    doc.saveas(path)


def test_dxf_summary_counts_blocks(tmp_path):
    dxf_drawing(tmp_path / "e101.dxf")
    summary, d, _, _ = run(tmp_path, "e101.dxf")
    assert summary["format"] == "dxf" and not summary["error"]
    assert d["quality"]["units"] == "in"
    text = text_of(d, "summary")
    assert "RECEPT 3" in text and "LIGHT 1" in text
    assert text.index("RECEPT 3") < text.index("LIGHT 1")
    inserts = next(t for t in d["tables"] if t["id"] == "inserts")
    assert inserts["rows"][0][:2] == ["block", "layer"] and len(inserts["rows"]) == 5


def test_dxf_text_and_dimension(tmp_path):
    dxf_drawing(tmp_path / "e101.dxf")
    _, d, _, _ = run(tmp_path, "e101.dxf")
    text = text_of(d, "text")
    assert "PANEL LP-2A" in text and "E-ANNO" in text
    assert "FEEDER 4#4/0 CU" in text
    assert "dimension 36" in text


def ifc_model(path: Path) -> list[str]:
    import ifcopenshell.api.aggregate
    import ifcopenshell.api.project
    import ifcopenshell.api.root
    import ifcopenshell.api.spatial
    import ifcopenshell.api.unit

    model = ifcopenshell.api.project.create_file(version="IFC4")
    project = ifcopenshell.api.root.create_entity(model, ifc_class="IfcProject", name="Test")
    ifcopenshell.api.unit.assign_unit(model)
    site = ifcopenshell.api.root.create_entity(model, ifc_class="IfcSite", name="Site")
    building = ifcopenshell.api.root.create_entity(model, ifc_class="IfcBuilding", name="Hall")
    storey = ifcopenshell.api.root.create_entity(model, ifc_class="IfcBuildingStorey", name="Level 1")
    ifcopenshell.api.aggregate.assign_object(model, relating_object=project, products=[site])
    ifcopenshell.api.aggregate.assign_object(model, relating_object=site, products=[building])
    ifcopenshell.api.aggregate.assign_object(model, relating_object=building, products=[storey])
    walls = [ifcopenshell.api.root.create_entity(model, ifc_class="IfcWall", name=f"W{n}") for n in (1, 2)]
    ifcopenshell.api.spatial.assign_container(model, relating_structure=storey, products=walls)
    model.write(str(path))
    return [w.GlobalId for w in walls]


def test_ifc_summary_and_elements(tmp_path):
    ids = ifc_model(tmp_path / "hall.ifc")
    summary, d, _, _ = run(tmp_path, "hall.ifc")
    assert summary["format"] == "ifc" and not summary["error"]
    assert d["quality"]["units"] == "mm"
    text = text_of(d, "summary")
    assert "IFC4" in text and "IfcWall 2" in text and "Level 1" in text
    elements = text_of(d, "elements")
    assert all(i in elements for i in ids) and "storey=Level 1" in elements
    table = next(t for t in d["tables"] if t["id"] == "elements")
    assert len(table["rows"]) >= 3


def test_image_ocr_is_inferred(tmp_path):
    png, _ = files.text_png("PUMP P-101")
    summary, d, _, _ = run(tmp_path, "tag.png", png)
    assert summary["format"] == "image" and not summary["error"]
    part = d["parts"][0]
    assert part["source"] == "ocr" and part["text"].startswith("[OCR, inferred] ")
    assert "P-101" in part["text"]
    assert d["quality"]["ocr"] == ["p1"]


def test_ocr_pages_marks_inferred(tmp_path):
    _, d, path, out = run(tmp_path, "scan.pdf", files.image_only_pdf(["PUMP P-101"] * 3))
    assert d["quality"]["scanned"] == ["p1", "p2", "p3"]
    assert digest.ocr_pages(path, [1, 2], out) == {"ocr": ["p1", "p2"], "error": ""}
    d = json.loads(Path(out).read_text())
    assert d["quality"]["ocr"] == ["p1", "p2"]
    for pid in ("p1", "p2"):
        part = next(p for p in d["parts"] if p["id"] == pid)
        assert part["source"] == "ocr" and part["text"].startswith("[OCR, inferred] ") and "P-101" in part["text"]
    assert next(p for p in d["parts"] if p["id"] == "p3")["source"] == "none"
    assert d["quality"]["scanned"] == ["p1", "p2", "p3"]


def _serve_image() -> str | None:
    if not shutil.which("docker"):
        return None
    out = subprocess.run(
        ["docker", "images", "--format", "{{.Repository}}:{{.Tag}}", "plebench-serve"],
        capture_output=True,
        text=True,
        check=False,
    )
    tags = [t for t in out.stdout.split() if t]
    return tags[0] if tags else None


@pytest.mark.docker
def test_ocr_worker_under_memory_cap(tmp_path):
    image = _serve_image()
    if image is None:
        pytest.skip("no serve image: run kit build first")
    (tmp_path / "scan.pdf").write_bytes(files.image_only_pdf(["PUMP P-101"]))
    script = (
        "import asyncio, json\n"
        "from ple.workers import Workers\n"
        "from workstation import digest\n"
        "s = digest.digest_file('/w/scan.pdf', 'scan.pdf', '/w/scan.json')\n"
        "r = asyncio.run(Workers(memory_mb=2560).call('workstation.digest:ocr_pages',"
        " {'path': '/w/scan.pdf', 'pages': [1], 'out': '/w/scan.json'}, timeout_sec=300))\n"
        "print(json.dumps({'ok': r.ok, 'value': r.value, 'error': r.error}))\n"
    )
    out = subprocess.run(
        ["docker", "run", "--rm", "--platform", "linux/amd64", "--entrypoint", "",
         "-v", f"{REPO}:/src:ro", "-v", f"{tmp_path}:/w", "-w", "/src", image,
         "/opt/harness/venv/bin/python", "-c", script],
        capture_output=True, text=True, timeout=600, check=False,
    )  # fmt: skip
    result = json.loads(out.stdout.strip().splitlines()[-1])
    assert result["ok"], result
    assert result["value"]["ocr"] == ["p1"]


@pytest.mark.docker
def test_image_ocr_in_the_serve_image(tmp_path):
    image = _serve_image()
    if image is None:
        pytest.skip("no serve image: run kit build first")
    png, _ = files.text_png("PANEL QX-417 RATED 63 A")
    (tmp_path / "tag.png").write_bytes(png)
    script = (
        "import asyncio, json\n"
        "from ple.workers import Workers\n"
        "r = asyncio.run(Workers(memory_mb=2560).call('workstation.digest:digest_file',"
        " {'path': '/w/tag.png', 'name': 'tag.png', 'out': '/w/tag.json'}, timeout_sec=300))\n"
        "d = json.load(open('/w/tag.json')) if r.ok else {}\n"
        "print(json.dumps({'ok': r.ok, 'value': r.value, 'error': r.error,"
        " 'text': ' '.join(p.get('text', '') for p in d.get('parts', []))}))\n"
    )
    out = subprocess.run(
        ["docker", "run", "--rm", "--platform", "linux/amd64", "--entrypoint", "",
         "-v", f"{REPO}:/src:ro", "-v", f"{tmp_path}:/w", "-w", "/src", image,
         "/opt/harness/venv/bin/python", "-c", script],
        capture_output=True, text=True, timeout=600, check=False,
    )  # fmt: skip
    result = json.loads(out.stdout.strip().splitlines()[-1])
    assert result["ok"], result
    assert not result["value"].get("error"), result
    assert "QX-417" in result["text"], result


def test_dxf_without_blocks_says_none(tmp_path):
    import ezdxf

    doc = ezdxf.new()
    doc.header["$INSUNITS"] = 0
    doc.modelspace().add_line((0, 0), (10, 0), dxfattribs={"layer": "S-GRID"})
    doc.saveas(tmp_path / "grid.dxf")
    _, d, _, _ = run(tmp_path, "grid.dxf")
    assert "Blocks in model space (top-level inserts): none" in text_of(d, "summary")
    assert "units not set" in text_of(d, "summary")


def test_dxf_counts_model_space_blocks_apart_from_paper_space(tmp_path):
    import ezdxf

    doc = ezdxf.new()
    doc.blocks.new(name="RECEPT").add_circle((0, 0), 1)
    doc.modelspace().add_blockref("RECEPT", (0, 0))
    doc.modelspace().add_blockref("RECEPT", (5, 0))
    doc.paperspace("Layout1").add_blockref("RECEPT", (1, 1))
    doc.saveas(tmp_path / "p.dxf")
    _, d, _, _ = run(tmp_path, "p.dxf")
    assert not d["error"], d["error"]
    text = text_of(d, "summary")
    assert "Blocks in model space (top-level inserts): RECEPT 2" in text
    assert "Blocks in paper space: RECEPT 1" in text


def framing(path: Path, outlines: int = 1) -> None:
    import ezdxf

    doc = ezdxf.new()
    doc.header["$INSUNITS"] = 2
    msp = doc.modelspace()
    msp.add_line((0, 0), (3, 0), dxfattribs={"layer": "S-BEAM"})
    msp.add_line((0, 0), (0, 4), dxfattribs={"layer": "S-BEAM"})
    for n in range(outlines):
        x = n * 20
        msp.add_lwpolyline([(x, 0), (x + 10, 0), (x + 10, 5), (x, 5)], close=True, dxfattribs={"layer": "S-DECK"})
    msp.add_arc((0, 0), 2, 0, 90, dxfattribs={"layer": "S-ANNO"})
    doc.saveas(path)


def test_dxf_geometry_by_layer(tmp_path):
    framing(tmp_path / "s201.dxf")
    _, d, _, _ = run(tmp_path, "s201.dxf")
    text = text_of(d, "summary")
    assert "Geometry by layer (model space, ft): S-DECK 1 entity 30 ft, 1 closed outline 50 sq ft;" in text
    assert "S-BEAM 2 entities 7 ft;" in text and "S-ANNO 1 entity 3.14 ft" in text
    geometry = next(t for t in d["tables"] if t["id"] == "geometry")
    assert geometry["rows"][0] == ["layer", "entities", "length", "closed", "area"]
    assert ["S-BEAM", "2", "7", "0", "0"] in geometry["rows"]


def test_dxf_outlines_table(tmp_path):
    framing(tmp_path / "s201.dxf", outlines=3)
    _, d, _, _ = run(tmp_path, "s201.dxf", max_rows=2)
    outlines = next(t for t in d["tables"] if t["id"] == "outlines")
    assert outlines["rows"][0] == ["layer", "handle", "vertices", "area", "xmin", "ymin", "xmax", "ymax"]
    first = outlines["rows"][1]
    assert first[0] == "S-DECK" and first[2:] == ["4", "50", "0", "0", "10", "5"]
    assert len(outlines["rows"]) == 3 and outlines["cut"] and outlines["rows_total"] == 4
    assert "outlines table cut at 2 of 3 closed outlines" in d["quality"]["notes"]
