"""IFC authoring: a model written from a description, issued through the desk and read back."""

import ifcopenshell
import ifcopenshell.util.element as ue

from ple import domain
from tests.test_orchestrator import run

SPEC = {
    "project": "QX hall",
    "units": "m",
    "storeys": [{"name": "Level 1", "elevation": 0.0}, {"name": "Level 2", "elevation": 4.5}],
    "elements": [
        {
            "type": "IfcWall",
            "name": "W1",
            "storey": "Level 1",
            "at": [0, 0, 0],
            "box": [6.0, 0.2, 3.0],
            "psets": {"Pset_WallCommon": {"FireRating": "2HR", "IsExternal": True}},
        },
        {
            "type": "IfcPipeSegment",
            "name": "CHW-1",
            "storey": "Level 2",
            "from": [1, 1, 3.2],
            "to": [9, 1, 3.2],
            "diameter": 0.15,
            "psets": {"QX_Design": {"FlowRate": 12.5}},
        },
    ],
}


async def write(tmp_path, spec, **extra):
    target, seen = tmp_path / "output" / "model.ifc", {}

    async def solve(session):
        seen["names"] = [s["function"]["name"] for s in domain.tool_specs(session)]
        if "ifc_write" in seen["names"]:
            seen["reply"] = await domain.call(session, "ifc_write", {"save_to": str(target), "spec": spec, **extra})

    await run(tmp_path, solve, f"Model the QX hall's walls and chilled-water pipe and write `{target}`.")
    return target, seen


async def test_an_ifc_model_is_written_from_a_spec(tmp_path):
    target, seen = await write(tmp_path, SPEC)
    assert seen["reply"].startswith("issued ") and "IfcWall 1" in seen["reply"] and "IfcPipeSegment 1" in seen["reply"]
    model = ifcopenshell.open(str(target))
    storeys = {s.Name: s for s in model.by_type("IfcBuildingStorey")}
    assert sorted(storeys) == ["Level 1", "Level 2"]
    wall = model.by_type("IfcWall")[0]
    assert ue.get_container(wall).Name == "Level 1" and wall.Representation is not None
    assert ue.get_psets(wall)["Pset_WallCommon"]["FireRating"] == "2HR"
    pipe = model.by_type("IfcPipeSegment")[0]
    assert ue.get_container(pipe).Name == "Level 2" and ue.get_psets(pipe)["QX_Design"]["FlowRate"] == 12.5
    assert model.by_type("IfcSite") and model.by_type("IfcBuilding")


async def test_elements_are_added_to_a_base_model(tmp_path):
    first, _ = await write(tmp_path, SPEC)
    base = tmp_path / "base.ifc"
    base.write_bytes(first.read_bytes())
    first.unlink()
    more = {"elements": [{"type": "IfcWall", "name": "W2", "storey": "Level 2", "at": [0, 5, 0], "box": [4, 0.2, 3]}]}
    target, _ = await write(tmp_path, more, base=str(base))
    model = ifcopenshell.open(str(target))
    assert sorted(w.Name for w in model.by_type("IfcWall")) == ["W1", "W2"] and len(model.by_type("IfcProject")) == 1


async def test_a_bad_spec_names_the_problem(tmp_path):
    bad = {"storeys": [{"name": "L1"}], "elements": [{"type": "IfcQxThing", "name": "X", "storey": "L1"}]}
    target, seen = await write(tmp_path, bad)
    assert seen["reply"].startswith("error:") and "IfcQxThing" in seen["reply"]
    assert b"IFCBUILDINGSTOREY" not in target.read_bytes()  # the intake placeholder is still there
    _, seen = await write(tmp_path, {"elements": [{"type": "IfcWall", "name": "W", "storey": "Nowhere"}]})
    assert "Nowhere" in seen["reply"]


async def test_ifcwrite_off_offers_no_tool(tmp_path, monkeypatch):
    monkeypatch.setenv("PLE_OFF", "ifcwrite")
    _, seen = await write(tmp_path, SPEC)
    assert "ifc_write" not in seen["names"]


async def test_no_ifc_tool_when_no_model_is_asked_for(tmp_path):
    seen = {}

    async def solve(session):
        seen["names"] = [s["function"]["name"] for s in domain.tool_specs(session)]

    await run(tmp_path, solve, f"Size the QX feeders and write `{tmp_path / 'output' / 'feeders.csv'}`.")
    assert "ifc_write" not in seen["names"]
