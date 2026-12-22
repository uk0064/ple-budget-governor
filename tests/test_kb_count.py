"""Quantity takeoff: counts of blocks, model elements, tags and drawn lengths across the current project files."""

from ple import kb
from tests import digest_files as files
from tests.test_kb_refs import PLAN, indexed  # noqa: F401 - the fixture is used by name


def dxf_bytes(tmp_path, receptacles: int = 3, name: str = "plan.dxf") -> bytes:
    import ezdxf

    doc = ezdxf.new()
    doc.header["$INSUNITS"] = 1
    for block in ("RECEPT", "LIGHT", "TB"):
        doc.blocks.new(name=block).add_circle((0, 0), 1)
    msp = doc.modelspace()
    for x in range(receptacles):
        msp.add_blockref("RECEPT", (x * 10, 5), dxfattribs={"layer": "E-POWER"})
    msp.add_blockref("RECEPT", (90, 5), dxfattribs={"layer": "E-POWER-EX"})
    for x in range(2):
        msp.add_blockref("LIGHT", (x * 20, 50), dxfattribs={"layer": "E-LITE"})
    msp.add_line((0, 0), (10, 0), dxfattribs={"layer": "E-CONDUIT"})
    msp.add_line((0, 0), (0, 5), dxfattribs={"layer": "E-CONDUIT"})
    doc.paperspace().add_blockref("TB", (0, 0))
    path = tmp_path / name
    doc.saveas(path)
    return path.read_bytes()


def ifc_bytes(tmp_path) -> bytes:
    from tests.test_digest_cad import ifc_model

    path = tmp_path / "hall.ifc"
    ifc_model(path)
    return path.read_bytes()


async def test_count_blocks_by_layer(indexed, tmp_path):  # noqa: F811
    session = await indexed({"plans/E-101.dxf": dxf_bytes(tmp_path)})
    lines = (await kb.call(session, "kb_count", {"what": "block"})).splitlines()
    assert lines[0] == "Blocks inserted in model space, by file, block and layer:"
    assert lines[1] == "file,block,layer,count"
    assert "plans/E-101.dxf,RECEPT,E-POWER,3" in lines
    assert "plans/E-101.dxf,RECEPT,E-POWER-EX,1" in lines
    assert "plans/E-101.dxf,LIGHT,E-LITE,2" in lines
    assert "total: 6" in lines
    assert "counted: plans/E-101.dxf" in lines
    assert "1 insert in paper space (title blocks, sheet views) not counted" in lines
    narrow = (await kb.call(session, "kb_count", {"what": "block", "name": "recept", "layer": "E-POWER*"})).splitlines()
    assert narrow[2:5] == ["plans/E-101.dxf,RECEPT,E-POWER,3", "plans/E-101.dxf,RECEPT,E-POWER-EX,1", "total: 4"]


async def test_count_lengths_by_layer(indexed, tmp_path):  # noqa: F811
    session = await indexed({"plans/E-101.dxf": dxf_bytes(tmp_path)})
    lines = (await kb.call(session, "kb_count", {"what": "length", "layer": "E-CONDUIT"})).splitlines()
    assert lines[1] == "file,layer,units,entities,length,closed,area"
    assert lines[2] == "plans/E-101.dxf,E-CONDUIT,in,2,15,0,0"
    assert "total: 15 in" in lines


async def test_count_elements_by_storey(indexed, tmp_path):  # noqa: F811
    session = await indexed({"models/hall.ifc": ifc_bytes(tmp_path)})
    lines = (await kb.call(session, "kb_count", {"what": "element", "name": "IfcWall"})).splitlines()
    assert lines[0] == "Model elements, by file, type and storey:"
    assert lines[1] == "file,type,storey,count"
    assert "models/hall.ifc,IfcWall,Level 1,2" in lines
    assert "total: 2" in lines


async def test_count_tags_per_page(indexed):  # noqa: F811
    session = await indexed({"plans/A-201.pdf": PLAN})
    lines = (await kb.call(session, "kb_count", {"what": "tag", "name": "AHU-1"})).splitlines()
    assert lines[1] == "file,tag,page,count"
    assert "plans/A-201.pdf,AHU-1,p1,2" in lines and "plans/A-201.pdf,AHU-1,p2,1" in lines
    assert "total: 3" in lines
    every = (await kb.call(session, "kb_count", {"what": "tag", "name": "ahu-*"})).splitlines()
    assert "plans/A-201.pdf,AHU-2,p1,1" in every and "total: 4" in every
    error = await kb.call(session, "kb_count", {"what": "tag"})
    assert error.startswith("error:") and "name" in error


async def test_count_skips_superseded_files(indexed, tmp_path):  # noqa: F811
    session = await indexed(
        {
            "plans/E-101_RevA.dxf": dxf_bytes(tmp_path, receptacles=2, name="a.dxf"),
            "plans/E-101_RevB.dxf": dxf_bytes(tmp_path, receptacles=3, name="b.dxf"),
        }
    )
    lines = (await kb.call(session, "kb_count", {"what": "block", "name": "RECEPT"})).splitlines()
    assert "plans/E-101_RevB.dxf,RECEPT,E-POWER,3" in lines
    assert not any(line.startswith("plans/E-101_RevA.dxf,") for line in lines)
    assert "counted: plans/E-101_RevB.dxf" in lines
    assert any(line.startswith("left out as not current: plans/E-101_RevA.dxf [not current: ") for line in lines)
    both = (
        await kb.call(session, "kb_count", {"what": "block", "name": "RECEPT", "include_superseded": True})
    ).splitlines()
    assert "plans/E-101_RevA.dxf,RECEPT,E-POWER,2" in both and "total: 7" in both
    assert any(line.startswith("counted: plans/E-101_RevA.dxf [not current: ") for line in both)


async def test_count_against_a_schedule(indexed, tmp_path):  # noqa: F811
    schedule = files.xlsx_sheets({"Devices": [["Type", "Qty"], ["recept", 4], ["LIGHT", 3], ["EXIT", 1]]})
    session = await indexed({"plans/E-101.dxf": dxf_bytes(tmp_path), "schedules/devices.xlsx": schedule})
    args = {"what": "block", "against": "schedules/devices.xlsx:Devices:Type:Qty"}
    lines = (await kb.call(session, "kb_count", args)).splitlines()
    at = lines.index("Against schedules/devices.xlsx table Devices, column Type, quantities in Qty:")
    assert lines[at + 1 :] == [
        "agree: RECEPT 4",
        "differ: EXIT counted 0, scheduled 1; LIGHT counted 2, scheduled 3",
    ]
    rows = (await kb.call(session, "kb_count", {**args, "against": "schedules/devices.xlsx:Devices:Type"})).splitlines()
    assert "Against schedules/devices.xlsx table Devices, column Type, one per row:" in rows
    assert "differ: EXIT counted 0, scheduled 1; LIGHT counted 2, scheduled 1; RECEPT counted 4, scheduled 1" in rows
    assert not any(line.startswith("agree:") for line in rows)
    bad = await kb.call(session, "kb_count", {**args, "against": "schedules/devices.xlsx:Devices:Tag"})
    assert bad.startswith("error:") and "Type, Qty" in bad


async def test_count_tags_against_a_schedule(indexed):  # noqa: F811
    schedule = files.xlsx_sheets({"Units": [["Tag", "Area"], ["AHU-1", "Roof"], ["AHU-3", "Roof"]]})
    session = await indexed({"plans/A-201.pdf": PLAN, "schedules/units.xlsx": schedule})
    lines = (
        await kb.call(session, "kb_count", {"what": "tag", "against": "schedules/units.xlsx:Units:Tag"})
    ).splitlines()
    assert "plans/A-201.pdf,AHU-1,p1,2" in lines
    assert "on the counted files: AHU-1 (3 mentions)" in lines
    assert "scheduled, on no counted file: AHU-3" in lines


async def test_count_follows_its_switch(indexed, tmp_path, monkeypatch):  # noqa: F811
    session = await indexed({"plans/E-101.dxf": dxf_bytes(tmp_path)})
    assert "kb_count" in [t["function"]["name"] for t in kb.tool_specs(session)]
    assert "kb_count" in kb.system_note(session)
    monkeypatch.setenv("PLE_OFF", "count")
    assert "kb_count" not in [t["function"]["name"] for t in kb.tool_specs(session)]
    assert "kb_count" not in kb.system_note(session)
    assert await kb.call(session, "kb_count", {"what": "block"}) is None


async def test_without_the_register_every_revision_is_counted_and_said_so(indexed, tmp_path, monkeypatch):  # noqa: F811
    session = await indexed(
        {
            "plans/E-101_RevA.dxf": dxf_bytes(tmp_path, receptacles=2, name="a.dxf"),
            "plans/E-101_RevB.dxf": dxf_bytes(tmp_path, receptacles=3, name="b.dxf"),
        }
    )
    monkeypatch.setenv("PLE_OFF", "docs")
    lines = (await kb.call(session, "kb_count", {"what": "block", "name": "RECEPT"})).splitlines()
    assert "total: 7" in lines
    assert (
        "which files are current is not known (the document register is off), so every revision is counted;"
        " pass path to count one file" in lines
    )
    assert "current files" not in kb.system_note(session)
