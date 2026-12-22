"""Values bound in PDFs and IFC models are read back, and PDF drawings give their drawn lengths."""

from ple import domain
from tests import digest_files as files
from tests.test_digest_cad import run as digest_run
from tests.test_orchestrator import run

LINES = "Feeder QX-1 voltage drop: 2.4 %\nFeeder QX-2 voltage drop: 3.6 %\nSummary of the QX feeders"


async def read_back(tmp_path, name, data, selector):
    target, seen = tmp_path / "output" / name, {}

    async def solve(session):
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        try:
            seen["values"], seen["header"], _ = await domain.read_where(session, f"{target}#{selector}")
        except LookupError as exc:
            seen["error"] = str(exc)

    await run(tmp_path, solve, f"Write `{target}`.")
    return seen


async def test_a_value_bound_in_a_pdf_is_read_back(tmp_path):
    seen = await read_back(tmp_path, "qx.pdf", files.vector_pdf([LINES]), "voltage drop")
    assert seen["values"] == [("Feeder QX-1 voltage drop", "2.4 %"), ("Feeder QX-2 voltage drop", "3.6 %")]


async def test_a_pdf_label_that_is_not_there_names_the_miss(tmp_path):
    seen = await read_back(tmp_path, "qx.pdf", files.vector_pdf([LINES]), "short circuit")
    assert "holds no line with `short circuit` and a number after it" in seen["error"]


def qx_model(path):
    import ifcopenshell.api.pset
    import ifcopenshell.api.root

    from tests.test_digest_cad import ifc_model

    ifc_model(path)
    import ifcopenshell

    model = ifcopenshell.open(str(path))
    for wall, rating in zip(model.by_type("IfcWall"), ("REI60", "REI30"), strict=True):
        pset = ifcopenshell.api.pset.add_pset(model, product=wall, name="Pset_WallCommon")
        ifcopenshell.api.pset.edit_pset(model, pset=pset, properties={"FireRating": rating})
    model.write(str(path))
    return path.read_bytes()


async def test_an_ifc_property_is_read_back(tmp_path):
    data = qx_model(tmp_path / "model.ifc")
    seen = await read_back(tmp_path, "hall.ifc", data, "IfcWall.Pset_WallCommon.FireRating")
    assert seen["values"] == [("W1", "REI60"), ("W2", "REI30")]
    missing = await read_back(tmp_path / "b", "hall.ifc", data, "IfcSlab.Pset_SlabCommon.FireRating")
    assert "has no IfcSlab" in missing["error"] and "IfcWall" in missing["error"]


async def test_richread_off(tmp_path, monkeypatch):
    monkeypatch.setenv("PLE_OFF", "richread")
    seen = await read_back(tmp_path, "qx.pdf", files.vector_pdf([LINES]), "voltage drop")
    assert "error" in seen and "values" not in seen


def drawing(scale: str, strokes: list[tuple[str, float, float]]) -> bytes:
    """One page: the scale note as text and each stroke (colour as `r g b`, width, length in points) drawn."""
    ops = [files.text_stream([scale])] if scale else []
    for n, (rgb, width, length) in enumerate(strokes):
        y = 400 - 20 * n
        ops.append(f"{rgb} RG {width} w 72 {y} m {72 + length:.4f} {y} l S".encode())
    return b"\n".join(ops)


def test_pdf_lengths_are_scaled_by_the_stated_scale(tmp_path):
    mm = 72 / 25.4
    pages = [
        drawing("SCALE 1:100", [("1 0 0", 0.5, 100 * mm), ("1 0 0", 0.5, 50 * mm), ("0 0 1", 1, 20 * mm)]),
        drawing("", [("0 0 0", 0.25, 30 * mm)]),
    ]
    _, d, _, _ = digest_run(tmp_path, "plan.pdf", files._pdf(pages), pdf_lengths=True)
    geometry = next(t for t in d["tables"] if t["id"] == "geometry")
    assert geometry["rows"][0] == ["layer", "entities", "length", "closed", "area"]
    assert geometry["rows"][1:] == [["p1 #ff0000 0.5pt", "2", "15", "0", "0"], ["p1 #0000ff 1pt", "1", "2", "0", "0"]]
    assert d["quality"]["units"] == "m"
    paper = next(t for t in d["tables"] if t["id"] == "paper")
    assert paper["rows"][1:] == [["p2 #000000 0.25pt", "1", "30", "0", "0"]]
    assert any("p2: no scale stated" in n for n in d["quality"]["notes"])


def test_an_imperial_scale_gives_feet(tmp_path):
    page = drawing('SCALE: 1/8" = 1\'-0"', [("0 0 0", 1, 72)])
    _, d, _, _ = digest_run(tmp_path, "plan.pdf", files._pdf([page]), pdf_lengths=True)
    geometry = next(t for t in d["tables"] if t["id"] == "geometry")
    assert geometry["rows"][1] == ["p1 #000000 1pt", "1", "8", "0", "0"] and d["quality"]["units"] == "ft"


def test_a_file_that_states_no_scale_has_no_paper_lengths(tmp_path):
    ruled = [drawing("Schedule of the QX feeders", [("0 0 0", 0.5, 150 * 72 / 25.4)]) for _ in range(3)]
    _, d, _, _ = digest_run(tmp_path, "spec.pdf", files._pdf(ruled), pdf_lengths=True)
    assert not any(t["id"] in ("geometry", "paper") for t in d["tables"])
    assert not any("no scale stated" in n for n in d["quality"]["notes"])


def test_unscaled_pages_of_a_drawing_set_share_one_note(tmp_path):
    pages = [drawing("SCALE 1:100", [("1 0 0", 0.5, 100)])] + [drawing("", [("0 0 0", 0.25, 30)]) for _ in range(8)]
    _, d, _, _ = digest_run(tmp_path, "plan.pdf", files._pdf(pages), pdf_lengths=True)
    notes = [n for n in d["quality"]["notes"] if "no scale stated" in n]
    assert notes == [
        "p2, p3, p4, p5, p6, p7 and 2 more: no scale stated; their drawn lengths are on paper, in mm (table paper)"
    ]


def test_pdflen_off_draws_no_lengths(tmp_path):
    page = drawing("SCALE 1:100", [("1 0 0", 0.5, 100)])
    _, d, _, _ = digest_run(tmp_path, "plan.pdf", files._pdf([page]))
    assert not any(t["id"] in ("geometry", "paper") for t in d["tables"])


def u_model(path, value):
    import ifcopenshell
    import ifcopenshell.api.pset

    from tests.test_digest_cad import ifc_model

    ifc_model(path)
    model = ifcopenshell.open(str(path))
    for wall in model.by_type("IfcWall"):
        pset = ifcopenshell.api.pset.add_pset(model, product=wall, name="Pset_WallCommon")
        ifcopenshell.api.pset.edit_pset(model, pset=pset, properties={"ThermalTransmittance": value})
    model.write(str(path))
    return path.read_bytes()


async def test_the_desk_reads_each_ifc_version_itself(tmp_path):
    good, poor = u_model(tmp_path / "good.ifc", 0.25), u_model(tmp_path / "poor.ifc", 0.5)
    target, seen = tmp_path / "output" / "hall.ifc", {}
    where = f"{target}#IfcWall.Pset_WallCommon.ThermalTransmittance"

    async def solve(session):
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(poor)
        await domain.call(session, "requirement", {"id": "R1", "text": "wall U", "limit": "<= 0.3", "where": where})

        async def old():
            return poor

        ours, theirs = await domain.scores(session, str(target), good, old)
        seen["passed"] = (ours.hard_passed, theirs.hard_passed)

    await run(tmp_path, solve, f"Write `{target}`.")
    assert seen["passed"] == (1, 0)
