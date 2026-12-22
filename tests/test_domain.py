"""The domain facade: one trial's engineering records, created at intake and offered to the model."""

import io
import json
import zipfile

from ple import checklist, domain, requirements
from ple.audit import AuditLine
from ple.issue import Score
from ple.manifest import Deliverable, Manifest
from ple.readback import content_of
from ple.workers import Workers
from tests.container import SandboxContainer


class FakeSession(SandboxContainer):
    """The parts of a session the domain layer uses: the workdir, the instruction and the file API."""

    def __init__(self, root, instruction="Write the report.", fail=False):
        super().__init__(root)
        self.workdir = str(root)
        self.instruction = instruction
        self.fail = fail

    async def exec(self, command, timeout_sec=120):
        if self.fail:
            raise RuntimeError("container went away")
        return await super().exec(command, timeout_sec)


def project(tmp_path):
    root = tmp_path / "work"
    (root / "specs").mkdir(parents=True)
    (root / "specs" / "Pump_Spec_RevA.txt").write_text("a")
    (root / "specs" / "Pump_Spec_RevB.txt").write_text("b")
    return root


async def start(session, deliverables=()):
    manifest = Manifest(session.workdir, list(deliverables))
    await domain.intake(session, manifest, Workers())
    return session


async def test_intake_builds_the_register_from_the_workdir(tmp_path):
    session = await start(FakeSession(project(tmp_path)))
    note = domain.intake_note(session)
    assert note.startswith("\n\nProject files: 2 under ")
    assert "specs/Pump_Spec_RevB.txt: latest of 2 versions (older: specs/Pump_Spec_RevA.txt)" in note
    assert "Take values only from current documents" in domain.system_note(session)


async def test_docs_switch_off_leaves_no_note(tmp_path, monkeypatch):
    monkeypatch.setenv("PLE_OFF", "docs")
    session = await start(FakeSession(project(tmp_path)))
    assert domain.intake_note(session) == ""
    assert "current documents" not in domain.system_note(session)


async def test_a_failed_scan_is_logged_not_raised(tmp_path, capsys):
    session = await start(FakeSession(project(tmp_path), fail=True))
    assert domain.intake_note(session) == ""
    assert "ple: register skipped: RuntimeError: container went away" in capsys.readouterr().err


async def test_a_root_workdir_is_not_scanned(tmp_path):
    session = FakeSession(project(tmp_path))
    session.workdir = "/"
    await start(session)
    assert domain.state_for(session).register is None


async def test_unknown_tools_are_not_domain_tools(tmp_path):
    session = await start(FakeSession(project(tmp_path)))
    assert await domain.call(session, "bash", {}) is None
    assert await domain.call(FakeSession(tmp_path), "bash", {}) is None  # no intake: no state


def issued(path, fmt, data):
    return AuditLine(path, "ok", f"{fmt}: read back", content={path: content_of(fmt, data)})


async def pumps_session(tmp_path, instruction=None):
    root = project(tmp_path)
    path = f"{root}/out/pumps.csv"
    text = instruction or f"Write `{path}` with columns `pump_id` and `flow_gpm`."
    session = await start(FakeSession(root, text), [Deliverable(path, "csv", "file")])
    return session, path


async def test_missing_column_without_a_near_match(tmp_path):
    session, path = await pumps_session(tmp_path)
    found = await domain.findings(session, [issued(path, "csv", b"pump_id,Flow\nP-1,120\n")])
    assert found == [f"{path}: has no column `flow_gpm`"]


async def test_near_match_is_named(tmp_path):
    session, path = await pumps_session(tmp_path)
    found = await domain.findings(session, [issued(path, "csv", b"pump_id,Flow GPM\nP-1,120\n")])
    assert found == [f"{path}: has no column `flow_gpm`; closest is `Flow GPM`"]


async def test_present_names_and_unread_files_give_no_findings(tmp_path):
    session, path = await pumps_session(tmp_path)
    assert await domain.findings(session, [issued(path, "csv", b"pump_id,flow_gpm\nP-1,120\n")]) == []
    assert await domain.findings(session, [AuditLine(path, "missing", "missing")]) == []


async def test_names_without_a_file_are_checked_against_every_table(tmp_path):
    root = project(tmp_path)
    a, b = f"{root}/out/a.csv", f"{root}/out/b.csv"
    text = f"Write `{a}` and `{b}`. Each row needs a `tag` field and a `qty` field."
    session = await start(FakeSession(root, text), [Deliverable(a, "csv", "file"), Deliverable(b, "csv", "file")])
    lines = [issued(a, "csv", b"tag,x\n1,2\n"), issued(b, "csv", b"y,z\n1,2\n")]
    assert await domain.findings(session, lines) == [f"{a}, {b}: has no column `qty`"]


async def test_sheets_and_keys_are_checked(tmp_path):
    root = project(tmp_path)
    r = f"{root}/out/r.json"
    text = f"Write `{r}` with keys `sum_usd` and `margin`."
    session = await start(FakeSession(root, text), [Deliverable(r, "json", "file")])
    data = b'{"summary": {"sum_usd": 10}, "Margin": 0.2}'
    assert await domain.findings(session, [issued(r, "json", data)]) == [
        f"{r}: has no key `margin`; closest is `Margin`"
    ]


async def test_citing_an_older_version_is_not_a_finding(tmp_path):
    root = project(tmp_path)
    memo = f"{root}/out/memo.md"
    session = await start(FakeSession(root, f"Write `{memo}`."), [Deliverable(memo, "text", "file")])
    assert await domain.findings(session, [issued(memo, "text", b"Basis: Pump_Spec_RevA.txt, section 3.")]) == []


async def test_checklist_switch_off_drops_names_and_the_coverage_pass(tmp_path, monkeypatch):
    monkeypatch.setenv("PLE_OFF", "checklist")
    asks = "1. Size the pumps.\n2. List the valves.\n3. Write `{path}` with columns `pump_id` and `flow_gpm`.\n"
    root = project(tmp_path)
    path = f"{root}/out/pumps.csv"
    session = await start(FakeSession(root, asks.format(path=path)), [Deliverable(path, "csv", "file")])
    assert await domain.findings(session, [issued(path, "csv", b"x\n1\n")]) == []
    assert domain.coverage_note(session) == ""
    assert domain.wants_content(session)  # the requirement and calculation records still read the files


async def test_coverage_note_lists_the_asks(tmp_path):
    root = project(tmp_path)
    session = await start(FakeSession(root, "1. Size the pumps.\n2. List the valves.\n"))
    assert domain.coverage_note(session).endswith("C1. Size the pumps.\nC2. List the valves.")


def test_findings_note_copy_and_cap():
    assert domain.findings_note([]) == ""
    note = domain.findings_note([f"problem {n}" for n in range(30)])
    assert note.startswith("These checks on your deliverables found problems:\n- problem 0\n")
    assert "- problem 24\n- and 5 more\n" in note
    assert note.endswith("Fix them if they are real; ignore any that do not apply.")


async def test_record_tools_are_offered_and_routed(tmp_path):
    session = await start(FakeSession(project(tmp_path)))
    assert [s["function"]["name"] for s in domain.tool_specs(session)] == [
        "requirement",
        "check",
        "calc",
        "calc_sheet",
        "decide",
        "checker",
    ]
    reply = await domain.call(session, "requirement", {"id": "R1", "text": "drop", "limit": "<= 3 %"})
    assert reply.startswith("Recorded R1")
    assert await domain.call(session, "check", {"id": "R1", "values": ["2 %"]}) == "R1 <= 3 %: met (1 value)"
    assert await domain.call(session, "check", "not an object") == "error: arguments must be an object"
    assert domain.tool_specs(FakeSession(tmp_path)) == []  # no intake: the sample's tools only


async def bound_session(tmp_path, where="out/pumps.csv#flow_gpm", files=None):
    root = project(tmp_path)
    (root / "out").mkdir()
    for name, data in (files or {"pumps.csv": b"pump_id,flow_gpm\nP-1,120\nP-2,90\n"}).items():
        (root / "out" / name).write_bytes(data)
    session = await start(FakeSession(root, "Size the pumps."))
    record = {"id": "R1", "text": "flow", "limit": ">= 100 gpm", "where": where}
    assert (await domain.call(session, "requirement", record)).startswith("Recorded R1")
    return session


async def test_check_without_values_reads_the_deliverable(tmp_path):
    session = await bound_session(tmp_path)
    reply = await domain.call(session, "check", {"id": "R1"})
    assert reply.splitlines() == ["R1 >= 100 gpm: not met (1 of 2 values) at out/pumps.csv#flow_gpm", "- row 3: 90"]
    assert domain.state_for(session).reqs.get("R1").checked_at == "out/pumps.csv#flow_gpm"


async def test_bound_check_reports_what_exists_when_the_location_is_wrong(tmp_path):
    session = await bound_session(tmp_path, "out/nothing.csv#flow_gpm")
    reply = await domain.call(session, "check", {"id": "R1"})
    assert reply == "error: cannot read out/nothing.csv#flow_gpm: out/nothing.csv is missing"
    session = await bound_session(tmp_path / "b", "out/pumps.csv#flow")
    reply = await domain.call(session, "check", {"id": "R1"})
    assert reply == (
        "error: cannot read out/pumps.csv#flow: out/pumps.csv has no column `flow`; columns: pump_id, flow_gpm"
    )
    zipped = io.BytesIO()
    with zipfile.ZipFile(zipped, "w") as zf:
        zf.writestr("other.csv", "a\n1\n")
    session = await bound_session(tmp_path / "c", "out/sub.zip:pumps.csv#flow_gpm", {"sub.zip": zipped.getvalue()})
    assert "out/sub.zip has no member pumps.csv; members: other.csv" in await domain.call(
        session, "check", {"id": "R1"}
    )


async def test_bound_requirements_are_rejudged_before_finishing(tmp_path):
    session = await bound_session(tmp_path)
    found = await domain.findings(session, [])
    assert found == ["R1 >= 100 gpm: not met at out/pumps.csv#flow_gpm: row 3: 90"]


async def test_a_bound_location_holding_no_numbers_is_not_a_finding(tmp_path):
    session = await bound_session(tmp_path, files={"pumps.csv": b"pump_id,flow_gpm\nP-1,TBD\n"})
    assert await domain.findings(session, []) == []
    assert requirement_block(session) == "Not closed: R1 not checked.\nRequirements:\n- R1 flow >= 100 gpm: not checked"


async def test_a_bound_location_that_cannot_be_read_is_not_a_finding(tmp_path):
    session = await bound_session(tmp_path, "out/pumps.csv#Flow!B2")
    assert await domain.findings(session, []) == []
    assert requirement_block(session) == "Not closed: R1 not checked.\nRequirements:\n- R1 flow >= 100 gpm: not checked"


async def test_a_failed_hard_requirement_is_a_finding_and_an_unchecked_one_is_not(tmp_path):
    session = await start(FakeSession(project(tmp_path), "Size the pumps."))
    await domain.call(session, "requirement", {"id": "R1", "text": "flow", "limit": ">= 100 gpm"})
    await domain.call(session, "requirement", {"id": "R2", "text": "head", "limit": ">= 50 ft"})
    await domain.call(session, "requirement", {"id": "R3", "text": "noise", "limit": "<= 60 dB", "kind": "soft"})
    await domain.call(session, "check", {"id": "R2", "values": ["40 ft"]})
    assert await domain.findings(session, []) == ["R2 >= 50 ft: not met when last checked (given values)"]
    block = domain.final_block(session)
    assert block.startswith(
        "Not closed: R1 not checked; R2 not met (value 1: 40 ft).\nRequirements:\n- R1 flow >= 100 gpm: not checked"
    )


async def test_calc_tool_and_its_findings(tmp_path):
    root = project(tmp_path)
    (root / "out").mkdir()
    (root / "out" / "r.json").write_text('{"drop_v": 7.9, "loads": [1, 2]}')
    session = await start(FakeSession(root, "Size the feeder."))
    assert [s["function"]["name"] for s in domain.tool_specs(session)] == [
        "requirement",
        "check",
        "calc",
        "calc_sheet",
        "decide",
        "checker",
    ]
    args = {"label": "drop", "expression": "2 * L * I * R", "unit": "V", "where": "out/r.json#drop_v"}
    args["inputs"] = ["L = 250 ft", "I = 120 A", "R = 0.1236 ohm/kft"]
    assert (await domain.call(session, "calc", args)).startswith("K1 drop = 7.416 V")
    await domain.call(session, "calc", {**args, "where": "out/r.json#loads"})
    await domain.call(session, "calc", {**args, "where": "out/r.json#nothing"})
    assert await domain.findings(session, []) == ["K1 drop = 7.416 V but out/r.json#drop_v shows 7.9"]
    assert "- calc: compute a number with units" in domain.system_note(session)


async def test_calc_switch_off_hides_the_tool(tmp_path, monkeypatch):
    monkeypatch.setenv("PLE_OFF", "calc")
    session = await start(FakeSession(project(tmp_path)))
    assert "calc" not in [s["function"]["name"] for s in domain.tool_specs(session)]
    assert await domain.call(session, "calc", {"label": "x", "expression": "1"}) is None


async def test_a_record_tool_that_raises_replies_with_an_error(tmp_path, monkeypatch, capsys):
    session = await start(FakeSession(project(tmp_path)))

    def boom(self, args):
        raise ZeroDivisionError("float division by zero")

    monkeypatch.setattr(domain.calc.Calculations, "run", boom)
    reply = await domain.call(session, "calc", {"label": "x", "expression": "1"})
    assert reply == "error: calc could not run: ZeroDivisionError: float division by zero"
    assert "ple: calc failed" in capsys.readouterr().err


async def test_one_failing_record_keeps_the_other_findings(tmp_path, monkeypatch):
    root = project(tmp_path)
    (root / "out").mkdir()
    (root / "out" / "r.json").write_text('{"a": 1, "b": 2}')
    session = await start(FakeSession(root))
    for where in ("out/r.json#a", "out/r.json#b"):
        await domain.call(session, "calc", {"label": "x", "expression": "5", "where": where})
    compare = domain.calc.Calculations.compare

    def flaky(self, c, raw, header=""):
        if c.id == "K1":
            raise OverflowError("too big")
        return compare(self, c, raw, header)

    monkeypatch.setattr(domain.calc.Calculations, "compare", flaky)
    assert await domain.findings(session, []) == ["K2 x = 5 but out/r.json#b shows 2"]


async def test_record_findings_run_with_audit_docs_and_checklist_off(tmp_path, monkeypatch):
    monkeypatch.setenv("PLE_OFF", "audit,docs,checklist")
    session = await bound_session(tmp_path)
    assert domain.wants_content(session)


async def test_recheck_judges_bound_requirements_again(tmp_path):
    session = await bound_session(tmp_path)
    await domain.call(session, "check", {"id": "R1"})
    assert ": not met" in domain.final_block(session)
    pumps = tmp_path / "work" / "out" / "pumps.csv"
    pumps.write_text("pump_id,flow_gpm\nP-1,120\nP-2,110\n")
    await domain.recheck(session, 10)
    assert "- R1 flow >= 100 gpm: met, checked at out/pumps.csv#flow_gpm" in domain.final_block(session)
    pumps.unlink()
    await domain.recheck(session, 10)
    assert requirement_block(session) == "Not closed: R1 not checked.\nRequirements:\n- R1 flow >= 100 gpm: not checked"


async def test_a_bound_file_past_the_read_limit_is_skipped_not_reported(tmp_path, monkeypatch):
    monkeypatch.setattr(domain, "MAX_BOUND_FILES", 1)
    data = b"pump_id,flow_gpm\nP-1,90\n"
    session = await bound_session(tmp_path, "out/a.csv#flow_gpm", {"a.csv": data, "b.csv": data})
    record = {"id": "R2", "text": "flow", "limit": ">= 100 gpm", "where": "out/b.csv#flow_gpm"}
    await domain.call(session, "requirement", record)
    assert await domain.findings(session, []) == ["R1 >= 100 gpm: not met at out/a.csv#flow_gpm: row 2: 90"]
    await domain.recheck(session, 10)
    assert "- R2 flow >= 100 gpm: not checked\n" in domain.final_block(session) + "\n"


def packed(files: dict[str, str]) -> bytes:
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as zf:
        for name, text in files.items():
            zf.writestr(name, text)
    return data.getvalue()


WIRE = "run,drop_pct\nA,2.1\nB,3.4\n"


async def pack_session(tmp_path, where, files=None, declared=("wire.csv",), extra=()):
    """A trial whose workdir is the folder above the task folder, with a zip deliverable inside the task folder."""
    root = project(tmp_path)
    out = root / "job" / "output"
    out.mkdir(parents=True)
    (out / "pack.zip").write_bytes(packed(files or {"wire.csv": WIRE}))
    deliverables = [Deliverable(str(out / "pack.zip"), "zip", "file", tuple(declared)), *extra]
    session = await start(FakeSession(root, "Size the feeder."), deliverables)
    record = {"id": "R1", "text": "drop", "limit": "<= 3 %", "where": where}
    assert (await domain.call(session, "requirement", record)).startswith("Recorded R1")
    return session


async def test_a_bare_member_name_is_judged_on_the_delivered_zip(tmp_path):
    session = await pack_session(tmp_path, "wire.csv#drop_pct")
    reply = await domain.call(session, "check", {"id": "R1"})
    at = "job/output/pack.zip:wire.csv#drop_pct"
    assert reply.splitlines() == [f"R1 <= 3 %: not met (1 of 2 values) at {at}", "- row 3: 3.4"]
    req = domain.state_for(session).reqs.get("R1")
    assert (req.where, req.checked_at) == (at, at)


async def test_a_member_the_instruction_did_not_name_is_found_in_the_delivered_zip(tmp_path):
    session = await pack_session(tmp_path, "wire.csv#drop_pct", {"pack/wire.csv": WIRE}, declared=())
    assert await domain.findings(session, []) == [
        "R1 <= 3 %: not met at job/output/pack.zip:pack/wire.csv#drop_pct: row 3: 3.4"
    ]
    assert domain.state_for(session).reqs.get("R1").where == "job/output/pack.zip:pack/wire.csv#drop_pct"


async def test_a_path_from_the_task_folder_is_judged_on_the_deliverable(tmp_path):
    session = await pack_session(tmp_path, "output/pack.zip:wire.csv#drop_pct")
    reply = await domain.call(session, "check", {"id": "R1"})
    assert reply.splitlines()[0] == "R1 <= 3 %: not met (1 of 2 values) at job/output/pack.zip:wire.csv#drop_pct"


async def test_a_file_that_is_not_a_deliverable_is_not_read_in_place_of_one(tmp_path):
    session = await pack_session(tmp_path, "build/table.csv#drop_pct")
    build = tmp_path / "work" / "job" / "build"
    build.mkdir()
    (build / "table.csv").write_text("run,drop_pct\nA,2.1\n")
    reply = await domain.call(session, "check", {"id": "R1"})
    pack = tmp_path / "work" / "job" / "output" / "pack.zip"
    assert reply == (
        f"error: cannot read build/table.csv#drop_pct: build/table.csv is missing; the deliverables are: {pack}"
    )
    assert domain.state_for(session).reqs.get("R1").where == "build/table.csv#drop_pct"


async def test_a_member_name_held_by_two_delivered_zips_is_not_guessed(tmp_path):
    root = tmp_path / "work"
    other = root / "job" / "spare.zip"
    session = await pack_session(tmp_path, "output/wire.csv#drop_pct", declared=())
    other.write_bytes(packed({"wire.csv": WIRE}))
    domain.state_for(session).deliverables += ((str(other), ()),)
    reply = await domain.call(session, "check", {"id": "R1"})
    assert reply.startswith("error: cannot read output/wire.csv#drop_pct: output/wire.csv is missing; the deliverables")
    assert domain.state_for(session).reqs.get("R1").where == "output/wire.csv#drop_pct"


async def test_a_calculation_bound_to_a_bare_member_name_is_compared_on_the_zip(tmp_path):
    session = await pack_session(tmp_path, "wire.csv#drop_pct", {"wire.csv": "run,drop_v\nA,7.9\n"})
    args = {"label": "drop", "expression": "2 * L * I * R", "unit": "V", "where": "wire.csv#drop_v"}
    args["inputs"] = ["L = 250 ft", "I = 120 A", "R = 0.1236 ohm/kft"]
    assert (await domain.call(session, "calc", args)).startswith("K1 drop = 7.416 V")
    found = await domain.findings(session, [])
    assert [f for f in found if f.startswith("K1")] == [
        "K1 drop = 7.416 V but job/output/pack.zip:wire.csv#drop_v shows 7.9"
    ]


async def test_a_declared_member_packed_under_a_folder_is_still_found(tmp_path):
    session = await pack_session(tmp_path, "wire.csv#drop_pct", {"pack/wire.csv": WIRE})
    reply = await domain.call(session, "check", {"id": "R1"})
    assert reply.splitlines()[0] == "R1 <= 3 %: not met (1 of 2 values) at job/output/pack.zip:pack/wire.csv#drop_pct"


async def test_a_missing_deliverable_is_named_by_its_own_path(tmp_path):
    session = await pack_session(tmp_path, "wire.csv#drop_pct")
    pack = tmp_path / "work" / "job" / "output" / "pack.zip"
    pack.unlink()
    reply = await domain.call(session, "check", {"id": "R1"})
    assert reply == (
        f"error: cannot read wire.csv#drop_pct: job/output/pack.zip is missing; the deliverables are: {pack}"
    )


async def test_findings_come_as_requirements_then_calculations_then_names(tmp_path):
    root = project(tmp_path)
    path = f"{root}/out/pumps.csv"
    text = f"Write `{path}` with columns `pump_id` and `flow_gpm`."
    session = await start(FakeSession(root, text), [Deliverable(path, "csv", "file")])
    data = b"pump_id,flow\nP-1,90\n"
    (root / "out").mkdir()
    (root / "out" / "pumps.csv").write_bytes(data)
    await domain.call(
        session, "requirement", {"id": "R1", "text": "flow", "limit": ">= 100 gpm", "where": f"{path}#flow"}
    )
    args = {"label": "flow", "expression": "a + b", "inputs": ["a = 60 gpm", "b = 35 gpm"], "unit": "gpm"}
    await domain.call(session, "calc", {**args, "where": f"{path}#flow"})
    assert await domain.findings(session, [issued(path, "csv", data)]) == [
        f"R1 >= 100 gpm: not met at {path}#flow: row 2: 90",
        f"K1 flow = 95 gpm but {path}#flow shows 90",
        f"{path}: has no column `flow_gpm`",
    ]


async def test_a_location_that_cannot_be_written_back_is_left_as_the_model_wrote_it(tmp_path):
    root = project(tmp_path)
    out = root / "job #3" / "out"
    out.mkdir(parents=True)
    (out / "t.csv").write_text(WIRE)
    session = await start(FakeSession(root, "Size the feeder."), [Deliverable(str(out / "t.csv"), "csv", "file")])
    await domain.call(
        session, "requirement", {"id": "R1", "text": "drop", "limit": "<= 3 %", "where": "out/t.csv#drop_pct"}
    )
    first = await domain.call(session, "check", {"id": "R1"})
    again = await domain.call(session, "check", {"id": "R1"})
    assert first.startswith("R1 <= 3 %: not met (1 of 2 values)") and again == first
    assert domain.state_for(session).reqs.get("R1").where == "out/t.csv#drop_pct"


async def test_a_member_written_with_its_folder_is_not_judged_on_another_folder(tmp_path):
    session = await pack_session(
        tmp_path, "job/output/pack.zip:v2/wire.csv#drop_pct", {"v1/wire.csv": WIRE}, declared=()
    )
    reply = await domain.call(session, "check", {"id": "R1"})
    assert reply == (
        "error: cannot read job/output/pack.zip:v2/wire.csv#drop_pct: job/output/pack.zip has no member"
        " v2/wire.csv; members: v1/wire.csv"
    )


async def test_a_missing_deliverable_named_exactly_is_not_looked_for_in_a_zip(tmp_path):
    loose = tmp_path / "work" / "job" / "output" / "wire.csv"
    session = await pack_session(
        tmp_path, "job/output/wire.csv#drop_pct", declared=(), extra=[Deliverable(str(loose), "csv", "file")]
    )
    reply = await domain.call(session, "check", {"id": "R1"})
    assert reply.startswith("error: cannot read job/output/wire.csv#drop_pct: job/output/wire.csv is missing")
    loose.write_text("run,drop_pct\nA,2.1\n")
    assert (await domain.call(session, "check", {"id": "R1"})).startswith("R1 <= 3 %: met")
    assert domain.state_for(session).reqs.get("R1").where == "job/output/wire.csv#drop_pct"


async def test_a_verdict_that_could_not_be_read_again_at_the_end_is_not_reported_as_met(tmp_path, monkeypatch):
    data = b"pump_id,flow_gpm\nP-1,120\n"
    session = await bound_session(tmp_path, "out/a.csv#flow_gpm", {"a.csv": data, "b.csv": data})
    record = {"id": "R2", "text": "flow", "limit": ">= 100 gpm", "where": "out/b.csv#flow_gpm"}
    await domain.call(session, "requirement", record)
    assert (await domain.call(session, "check", {"id": "R2"})).startswith("R2 >= 100 gpm: met")
    monkeypatch.setattr(domain, "MAX_BOUND_FILES", 1)
    await domain.recheck(session, 10)
    block = domain.final_block(session)
    assert "- R1 flow >= 100 gpm: met, checked at out/a.csv#flow_gpm" in block
    assert "- R2 flow >= 100 gpm: not checked\n" in block + "\n"


async def test_unchecked_gives_the_reason_for_each_requirement_left_unchecked(tmp_path):
    session = await bound_session(tmp_path, "results/a.csv#flow_gpm", {"pumps.csv": b"pump_id,flow_gpm\nP-1,TBD\n"})
    for rid, extra in (("R2", {}), ("R3", {"where": "out/pumps.csv#flow_gpm"}), ("R4", {}), ("R5", {"kind": "soft"})):
        await domain.call(session, "requirement", {"id": rid, "text": "flow", "limit": ">= 100 gpm", **extra})
    await domain.call(session, "check", {"id": "R4", "values": ["90 gpm"]})
    await domain.recheck(session, 10)
    assert domain.unchecked(session) == [
        "R1: results/a.csv is missing",
        "R2: never checked",
        "R3: no numbers at out/pumps.csv#flow_gpm",
    ]


async def test_unchecked_is_empty_without_the_requirement_records(tmp_path, monkeypatch):
    session = await bound_session(tmp_path, "results/a.csv#flow_gpm")
    monkeypatch.setenv("PLE_OFF", "reqs")
    assert domain.unchecked(session) == []


LONG = "shortnote"  # off: the check note and the final message say all they did before it was shortened


async def test_with_the_short_note_off_a_citation_of_an_older_version_is_found(tmp_path, monkeypatch):
    monkeypatch.setenv("PLE_OFF", LONG)
    root = project(tmp_path)
    memo = f"{root}/out/memo.md"
    session = await start(FakeSession(root, f"Write `{memo}`."), [Deliverable(memo, "text", "file")])
    found = await domain.findings(session, [issued(memo, "text", b"Basis: Pump_Spec_RevA.txt, section 3.")])
    assert found == [
        (
            f"{memo} cites specs/Pump_Spec_RevA.txt, which looks superseded (older version of "
            "specs/Pump_Spec_RevB.txt); cite the current document unless the older one is meant"
        )
    ]


async def test_with_the_short_note_off_what_could_not_be_read_is_a_finding(tmp_path, monkeypatch):
    monkeypatch.setenv("PLE_OFF", LONG)
    session = await bound_session(tmp_path, files={"pumps.csv": b"pump_id,flow_gpm\nP-1,TBD\n"})
    assert await domain.findings(session, []) == ["R1 reads no numbers at out/pumps.csv#flow_gpm"]
    assert requirement_block(session) == (
        "Not closed: R1 not checked.\nRequirements:\n- R1 flow >= 100 gpm: not checked (no numbers at out/pumps.csv#flow_gpm)"
    )
    session = await bound_session(tmp_path / "second", "out/pumps.csv#Flow!B2")
    found = await domain.findings(session, [])
    assert found == ["R1: cannot read out/pumps.csv#Flow!B2: out/pumps.csv has no sheet `Flow`; sheets: none"]


async def test_with_the_short_note_off_an_unchecked_requirement_is_a_finding(tmp_path, monkeypatch):
    monkeypatch.setenv("PLE_OFF", LONG)
    session = await start(FakeSession(project(tmp_path), "Size the pumps."))
    await domain.call(session, "requirement", {"id": "R1", "text": "flow", "limit": ">= 100 gpm"})
    await domain.call(session, "requirement", {"id": "R2", "text": "head", "limit": ">= 50 ft"})
    await domain.call(session, "check", {"id": "R2", "values": ["40 ft"]})
    assert await domain.findings(session, []) == [
        "R1 >= 100 gpm has not been checked",
        "R2 >= 50 ft: not met when last checked (given values)",
    ]


async def test_with_the_short_note_off_a_calculation_that_cannot_be_compared_is_a_finding(tmp_path, monkeypatch):
    monkeypatch.setenv("PLE_OFF", LONG)
    root = project(tmp_path)
    (root / "out").mkdir()
    (root / "out" / "r.json").write_text('{"drop_v": 7.9, "loads": [1, 2]}')
    session = await start(FakeSession(root, "Size the feeder."))
    args = {"label": "drop", "expression": "i * r", "inputs": ["i = 20.6 A", "r = 0.36 ohm"], "unit": "V"}
    await domain.call(session, "calc", {**args, "where": "out/r.json#drop_v"})
    await domain.call(session, "calc", {**args, "where": "out/r.json#loads"})
    await domain.call(session, "calc", {**args, "where": "out/r.json#nothing"})
    assert await domain.findings(session, []) == [
        "K1 drop = 7.416 V but out/r.json#drop_v shows 7.9",
        "K2 binds to 2 values at out/r.json#loads; bind a calculation to one cell or key",
        "K3: cannot read out/r.json#nothing: out/r.json has no key `nothing`; keys: drop_v, loads",
    ]


async def test_with_the_short_note_off_names_come_first_and_the_note_opens_as_before(tmp_path, monkeypatch):
    monkeypatch.setenv("PLE_OFF", LONG)
    root = project(tmp_path)
    path = f"{root}/out/pumps.csv"
    text = f"Write `{path}` with columns `pump_id` and `flow_gpm`."
    session = await start(FakeSession(root, text), [Deliverable(path, "csv", "file")])
    data = b"pump_id,flow\nP-1,90\n"
    (root / "out").mkdir()
    (root / "out" / "pumps.csv").write_bytes(data)
    record = {"id": "R1", "text": "flow", "limit": ">= 100 gpm", "where": f"{path}#flow"}
    await domain.call(session, "requirement", record)
    found = await domain.findings(session, [issued(path, "csv", data)])
    assert found == [f"{path}: has no column `flow_gpm`", f"R1 >= 100 gpm: not met at {path}#flow: row 2: 90"]
    assert domain.findings_note(found).startswith("These checks on your records and deliverables found problems:\n")


async def test_with_the_short_note_off_the_document_names_alone_ask_for_content(tmp_path, monkeypatch):
    session = await start(FakeSession(project(tmp_path), "Size the pumps."))
    monkeypatch.setenv("PLE_OFF", "checklist,reqs,calc,bounds,provenance,asks")
    assert not domain.wants_content(session)
    monkeypatch.setenv("PLE_OFF", "checklist,reqs,calc,bounds,provenance,asks," + LONG)
    assert domain.wants_content(session)


async def test_with_resolve_off_a_location_is_read_only_as_written(tmp_path, monkeypatch):
    monkeypatch.setenv("PLE_OFF", "resolve")
    session = await pack_session(tmp_path, "wire.csv#drop_pct")
    reply = await domain.call(session, "check", {"id": "R1"})
    assert reply == "error: cannot read wire.csv#drop_pct: wire.csv is missing"
    assert domain.state_for(session).reqs.get("R1").where == "wire.csv#drop_pct"


async def test_with_resolve_off_a_member_under_a_folder_is_not_found_from_its_name(tmp_path, monkeypatch):
    monkeypatch.setenv("PLE_OFF", "resolve")
    session = await pack_session(tmp_path / "a", "job/output/pack.zip:wire.csv#drop_pct", {"pack/wire.csv": WIRE})
    reply = await domain.call(session, "check", {"id": "R1"})
    assert reply.startswith(
        "error: cannot read job/output/pack.zip:wire.csv#drop_pct: job/output/pack.zip has no member"
    )
    exact = await pack_session(tmp_path / "b", "job/output/pack.zip:wire.csv#drop_pct")
    assert (await domain.call(exact, "check", {"id": "R1"})).startswith("R1 <= 3 %: not met (1 of 2 values)")


async def test_with_the_short_note_on_only_a_content_flagged_citation_is_found(tmp_path):
    from ple.docfacts import Facts, Listing

    root = project(tmp_path)
    (root / "dwg").mkdir()
    (root / "dwg" / "E-210_Lighting.txt").write_text("c")
    memo = f"{root}/out/memo.md"
    session = await start(FakeSession(root, f"Write `{memo}`."), [Deliverable(memo, "text", "file")])
    register = domain.register_for(session)
    register.add_facts("dwg/E-210_Lighting.txt", Facts(number="E-210", revision="C", kind="drawing"))
    listing = Listing("E-210", "C", "", "superseded", "p1", "E-210 C superseded")
    register.add_facts("admin/TR-031.pdf", Facts(number="TR-031", kind="change", listings=(listing,)))
    text = b"Basis: Pump_Spec_RevA.txt, section 3; lighting per E-210 Rev C, note 4."
    found = await domain.findings(session, [issued(memo, "text", text)])
    assert found == [
        (
            f"{memo} cites dwg/E-210_Lighting.txt, which looks superseded (admin/TR-031.pdf lists E-210 rev C as"
            " superseded); cite the current document unless the older one is meant"
        )
    ]


async def test_register_for_needs_the_docs_switch(tmp_path, monkeypatch):
    root = project(tmp_path)
    session = await start(FakeSession(root))
    assert domain.register_for(session) is domain.state_for(session).register is not None
    monkeypatch.setenv("PLE_OFF", "docs")
    session = await start(FakeSession(root))
    assert domain.register_for(session) is None


def test_final_block_survives_an_error(monkeypatch):
    from types import SimpleNamespace

    class Broken:
        def final_block(self, **_):
            raise RuntimeError("index closed")

    monkeypatch.setattr(domain, "state_for", lambda session: SimpleNamespace(reqs=Broken()))
    assert domain.final_block(object()) == ""


async def test_bounds_reach_the_short_note(tmp_path, monkeypatch):
    monkeypatch.setenv("PLE_OFF", "docs,checklist,reqs,calc")
    session, path = await pumps_session(tmp_path)
    assert domain.wants_content(session)
    line = issued(path, "csv", b"feeder,vd_pct\nF-1,2.5\nF-2,31.5\n")
    assert await domain.findings(session, [line]) == [
        (
            f"{path}: column `vd_pct` row 3 value 31.5 % is outside the usual range 0 to 10 % for voltage drop;"
            " check its units"
        )
    ]
    monkeypatch.setenv("PLE_OFF", "docs,checklist,reqs,calc,bounds,provenance,asks")
    assert not domain.wants_content(session)
    assert await domain.findings(session, [line]) == []


async def test_the_requirement_tool_takes_same_as(tmp_path):
    session = await start(FakeSession(project(tmp_path)))
    spec = next(s for s in domain.tool_specs(session) if s["function"]["name"] == "requirement")
    assert "same_as" in spec["function"]["parameters"]["properties"]
    assert "inferred" in spec["function"]["parameters"]["properties"]["status"]["enum"]
    await domain.call(session, "requirement", {"id": "R3", "text": "drop", "limit": "<= 3 %"})
    reply = await domain.call(session, "requirement", {"id": "R7", "text": "drop", "limit": "<= 5 %", "same_as": "R3"})
    assert "\n- R7 and R3 disagree: <= 5 % against <= 3 %" in reply


async def ledger_session(tmp_path):
    from ple.docfacts import Facts

    root = tmp_path / "work"
    for rel in ("specs/QX_Spec_26.txt", "dwg/QX-E-210.txt", "notes/memo_a.txt", "notes/memo_b.txt"):
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(rel)
    session = await start(FakeSession(root))
    register = domain.state_for(session).register
    register.add_facts("specs/QX_Spec_26.txt", Facts(number="QX-26", kind="specification"))
    register.add_facts("dwg/QX-E-210.txt", Facts(number="QX-E-210", kind="drawing"))
    register.add_facts("notes/memo_a.txt", Facts(kind="correspondence", date="2026-03-01"))
    register.add_facts("notes/memo_b.txt", Facts(kind="correspondence", date="2026-03-01"))
    return session


def drop(rid, limit, source, **extra):
    return {"id": rid, "text": "feeder voltage drop", "limit": limit, "source": source, **extra}


async def test_precedence_settles_a_conflict(tmp_path):
    session = await ledger_session(tmp_path)
    state = domain.state_for(session)
    await domain.call(session, "requirement", drop("R3", "<= 3 %", "specs/QX_Spec_26.txt 2.3"))
    reply = await domain.call(session, "requirement", drop("R7", "<= 5 %", "dwg/QX-E-210.txt note 4", same_as="R3"))
    assert reply.endswith("\n- R3 governs over R7 (specification before drawing); R7 is now superseded (D1)")
    r3, r7 = state.reqs.get("R3"), state.reqs.get("R7")
    assert (r3.status, r7.status) == ("confirmed", "superseded")
    assert r7.superseded_by == "superseded by R3 (specification before drawing)"
    d = state.decisions.items()[0]
    assert (d.by, d.choice, d.feeds) == ("precedence", "R3", ("R3", "R7"))
    block = domain.final_block(session)
    assert "- R7 feeder voltage drop <= 5 % (dwg/QX-E-210.txt note 4): superseded by R3 (specification before" in block
    assert block.endswith(
        "\nDecisions:\n- D1 Which of R3 and R7 governs? R3 (specification before drawing; by the order of precedence)"
    )


async def test_a_tie_stays_conflicted(tmp_path):
    session = await ledger_session(tmp_path)
    state = domain.state_for(session)
    await domain.call(session, "requirement", drop("R3", "<= 3 %", "notes/memo_a.txt"))
    reply = await domain.call(session, "requirement", drop("R7", "<= 5 %", "notes/memo_b.txt", same_as="R3"))
    assert reply.endswith(
        "\n- R7 and R3 disagree: <= 5 % against <= 3 %, and no order of precedence settles it (no order between two"
        " correspondence documents of the same status and date); decide which governs and name its id in choice"
        " (D1)"
    )
    assert (state.reqs.get("R3").status, state.reqs.get("R7").status) == ("conflicted", "conflicted")
    d = state.decisions.items()[0]
    assert (d.by, d.question, d.between) == ("open", "Which of R7 and R3 governs?", ("R7", "R3"))
    reply = await domain.call(session, "decide", {"question": "Which of R7 and R3 governs?", "choice": "both"})
    assert reply.endswith(" Name one of R7, R3 in choice to settle the conflict.")
    reply = await domain.call(
        session,
        "decide",
        {"id": "D1", "question": "Which of R7 and R3 governs?", "choice": "R3: the owner confirmed it"},
    )
    assert reply == (
        "Updated D1: Which of R7 and R3 governs? R3: the owner confirmed it. Feeds R7, R3. R7 is now superseded by R3."
    )
    assert (state.reqs.get("R3").status, state.reqs.get("R7").status) == ("confirmed", "superseded")
    assert state.reqs.get("R7").superseded_by == "superseded by R3 (decision D1)"


async def test_failing_check_points_to_decisions(tmp_path):
    session = await start(FakeSession(project(tmp_path)))
    await domain.call(session, "requirement", {"id": "R3", "text": "drop", "limit": "<= 3 %"})
    await domain.call(session, "decide", {"question": "Which conductor?", "choice": "#6 AWG copper", "feeds": ["R3"]})
    reply = await domain.call(session, "check", {"id": "R3", "values": ["3.4 %"]})
    assert reply.endswith(
        "\nDecisions that feed R3: D1 (Which conductor? #6 AWG copper). Revisit them before retrying."
    )
    assert await domain.findings(session, []) == ["R3 <= 3 %: not met when last checked (given values); revisit D1"]
    reply = await domain.call(session, "check", {"id": "R3", "values": ["2.4 %"]})
    assert "Decisions" not in reply


async def test_a_superseded_requirement_is_not_pressed(tmp_path, monkeypatch):
    monkeypatch.setenv("PLE_OFF", "namehint")  # a name alone supersedes
    session = await ledger_session(tmp_path)
    await domain.call(session, "requirement", drop("R3", "<= 3 %", "specs/QX_Spec_26.txt 2.3"))
    await domain.call(session, "requirement", drop("R7", "<= 5 %", "dwg/QX-E-210.txt note 4", same_as="R3"))
    reply = await domain.call(session, "check", {"id": "R7", "values": ["6 %"]})
    assert reply.endswith("\nR7 is superseded by R3 (specification before drawing); its limit does not govern.")
    assert await domain.findings(session, []) == []
    session = await start(FakeSession(project(tmp_path / "other")))
    await domain.call(
        session, "requirement", {"id": "R1", "text": "flow", "limit": ">= 100 gpm", "source": "Pump_Spec_RevA.txt"}
    )
    assert await domain.findings(session, []) == [
        "R1 comes from specs/Pump_Spec_RevA.txt, which is not current; record the limit the current document gives"
    ]


async def test_ledger_off_hides_the_tool(tmp_path, monkeypatch):
    monkeypatch.setenv("PLE_OFF", "ledger")
    session = await ledger_session(tmp_path)
    names = [s["function"]["name"] for s in domain.tool_specs(session)]
    assert "decide" not in names and "requirement" in names
    assert "- decide:" not in domain.system_note(session)
    assert await domain.call(session, "decide", {"question": "q", "choice": "c"}) is None
    await domain.call(session, "requirement", drop("R3", "<= 3 %", "specs/QX_Spec_26.txt 2.3"))
    reply = await domain.call(session, "requirement", drop("R7", "<= 5 %", "dwg/QX-E-210.txt note 4", same_as="R3"))
    assert reply.endswith("both are conflicted until one governs")
    monkeypatch.delenv("PLE_OFF")
    session = await ledger_session(tmp_path)
    assert "- decide:" in domain.system_note(session)


def checker_log(tmp_path, monkeypatch, *entries):
    tools = tmp_path / "tools"
    tools.mkdir(exist_ok=True)
    monkeypatch.setenv("PLE_TOOLS_DIR", str(tools))
    with open(tools / "checks.jsonl", "a") as f:
        f.writelines((entry if isinstance(entry, str) else json.dumps(entry)) + "\n" for entry in entries)


def line(rid, passed, check="compare", detail="", **extra):
    return {"check": check, "rid": rid, "passed": passed, "detail": detail, "margin": None, **extra}


async def test_checker_lines_set_outcomes(tmp_path, monkeypatch):
    session = await start(FakeSession(project(tmp_path)))
    domain.set_tools(session, ("ple_checks",))
    reqs = domain.state_for(session).reqs
    await domain.call(session, "requirement", {"id": "R1", "text": "drop", "limit": "<= 3 %"})
    await domain.call(session, "requirement", {"id": "R2", "text": "clear access to the valves"})
    checker_log(
        tmp_path,
        monkeypatch,
        line("R1", False, detail="3.4 % does not meet <= 3 %", value="3.4 %", limit="<= 3 %"),
        line("R1", True, detail="2.8 % meets <= 3 %", value="2.8 %", limit="<= 3 %"),
        line("R2", False, "clearance", "gap 0.5 against 1 required"),
        line("R9", True),
        line(None, False),
    )
    assert await domain.read_checks(session) == 3
    r1, r2 = reqs.get("R1"), reqs.get("R2")
    assert (r1.outcome, r1.checked_at, r1.failing) == ("met", "checker: compare", "")
    assert (r2.outcome, r2.checked_at, r2.failing) == ("not met", "checker: clearance", "gap 0.5 against 1 required")
    assert await domain.findings(session, []) == ["R2 not met (checker: clearance gap 0.5 against 1 required)"]
    checker_log(tmp_path, monkeypatch, line("R1", False, detail="3.2 % does not meet <= 3 %", value="3.2 %"))
    assert await domain.read_checks(session) == 1
    assert reqs.get("R1").outcome == "not met"
    await domain.call(session, "check", {"id": "R1", "values": ["2.5 %"]})
    assert await domain.read_checks(session) == 0
    assert reqs.get("R1").outcome == "met"  # an older checker line never undoes a later check
    domain.set_tools(session, ())
    checker_log(tmp_path, monkeypatch, line("R1", False))
    assert await domain.read_checks(session) == 0  # without the uploaded checks there is no log to read


async def test_bad_checker_lines_are_skipped(tmp_path, monkeypatch, capsys):
    session = await start(FakeSession(project(tmp_path)))
    domain.set_tools(session, ("ple_checks",))
    await domain.call(session, "requirement", {"id": "R1", "text": "drop", "limit": "<= 3 %"})
    checker_log(
        tmp_path,
        monkeypatch,
        "not json",
        '{"rid": "R1"}',
        '{"rid": "R1", "passed": "yes"}',
        line("R1", True, value="2 %"),
    )
    assert await domain.read_checks(session) == 1
    assert "ple: checker log: 3 bad lines skipped" in capsys.readouterr().err
    rewritten = json.dumps(line("R1", False, value="4 %"))
    (tmp_path / "tools" / "checks.jsonl").write_text(rewritten + "\n")  # rewritten from scratch
    assert await domain.read_checks(session) == 1
    assert domain.state_for(session).reqs.get("R1").outcome == "not met"


def basis_sentences(monkeypatch, text, where="criteria/QX_Criteria.txt p1"):
    from ple import basis, kb

    monkeypatch.setattr(kb, "requirement_sentences", lambda session: basis.requirement_sentences(text, where))


async def test_unrecorded_basis_requirements_are_listed(tmp_path, monkeypatch):
    basis_sentences(
        monkeypatch,
        "Feeder voltage drop shall not exceed 3 %. Cover shall be at least 24 in. Each pump shall deliver at least"
        " 120 gpm.",
    )
    session, path = await pumps_session(tmp_path)
    await domain.call(session, "requirement", {"id": "R1", "text": "drop", "limit": "<= 3 %"})
    found = await domain.findings(session, [issued(path, "csv", b"pump_id,flow_gpm\nQ-1,120\n")])
    assert found == [
        (
            "The basis of design states requirements not in the records or the deliverables:"
            ' criteria/QX_Criteria.txt p1: "Cover shall be at least 24 in."'
        )
    ]


async def test_recorded_or_delivered_numbers_are_not_listed(tmp_path, monkeypatch):
    basis_sentences(monkeypatch, "Cover shall be at least 24 in.")
    session, path = await pumps_session(tmp_path)
    await domain.call(session, "requirement", {"id": "R1", "text": "cover", "limit": ">= 2 ft"})
    assert await domain.findings(session, [issued(path, "csv", b"pump_id,flow_gpm\nQ-1,120\n")]) == []


async def test_basis_coverage_follows_its_switch_and_the_records(tmp_path, monkeypatch):
    basis_sentences(monkeypatch, "Cover shall be at least 24 in.")
    monkeypatch.setenv("PLE_OFF", "coverage")
    session, _ = await pumps_session(tmp_path)
    assert await domain.findings(session, []) == []
    monkeypatch.setenv("PLE_OFF", "reqs")
    session, _ = await pumps_session(tmp_path / "b")
    assert await domain.findings(session, []) == []


async def test_calc_sheet_tool_writes_the_calculations(tmp_path, monkeypatch):
    session, _ = await pumps_session(tmp_path)
    root = tmp_path / "work"
    assert "calc_sheet" in [s["function"]["name"] for s in domain.tool_specs(session)]
    assert await domain.call(session, "calc_sheet", {"save_to": "notes/calcs.md"}) == (
        "error: no calculation is recorded yet; record each with calc first"
    )
    slab = {"label": "Slab area", "expression": "a * b", "inputs": ["a = 30 ft", "b = 40 ft"], "unit": "ft2"}
    await domain.call(session, "calc", slab)
    reply = await domain.call(session, "calc_sheet", {"save_to": "notes/calcs.csv"})
    assert reply == f"calc sheet of 1 calculation saved to {root}/notes/calcs.csv"
    assert (root / "notes" / "calcs.csv").read_text().splitlines() == [
        "id,calculation,formula,inputs,reference,result",
        'K1,Slab area,a * b,"a = 30 ft, b = 40 ft",,1200 ft2',
    ]
    assert (await domain.call(session, "calc_sheet", {"save_to": "notes/c.md", "ids": ["K7"]})).startswith(
        "error: no calculation K7"
    )
    assert (await domain.call(session, "calc_sheet", {"save_to": "notes/c.txt", "format": "pdf"})).startswith(
        "error: format must be md or csv"
    )
    monkeypatch.setenv("PLE_OFF", "calcsheet")
    assert "calc_sheet" not in [s["function"]["name"] for s in domain.tool_specs(session)]
    assert await domain.call(session, "calc_sheet", {"save_to": "notes/calcs.md"}) is None


async def test_checker_lines_are_judged_against_the_recorded_limit(tmp_path, monkeypatch):
    session = await start(FakeSession(project(tmp_path)))
    domain.set_tools(session, ("ple_checks",))
    reqs = domain.state_for(session).reqs
    await domain.call(session, "requirement", {"id": "R3", "text": "feeder drop", "limit": "<= 3 %"})
    checker_log(tmp_path, monkeypatch, line("R3", True, "voltage_drop", value=166.7, unit="%"))
    assert await domain.read_checks(session) == 1
    assert (reqs.get("R3").outcome, reqs.get("R3").failing) == ("not met", "166.7 % does not meet <= 3 %")
    checker_log(tmp_path, monkeypatch, line("R3", True, value="2.5 %", limit="<= 5 %"))
    assert await domain.read_checks(session) == 1
    assert reqs.get("R3").outcome == "met"
    checker_log(tmp_path, monkeypatch, line("R3", False, limit="<= 2 %"), line("R3", None, "voltage_drop"))
    assert await domain.read_checks(session) == 0  # another limit and no value, or no verdict: nothing to judge
    assert reqs.get("R3").outcome == "met"
    checker_log(tmp_path, monkeypatch, line("R3", False, detail="over", limit="<= 3.0 %"))
    assert await domain.read_checks(session) == 1  # the recorded limit itself: the checker's verdict stands
    assert reqs.get("R3").outcome == "not met"


async def test_unranked_sources_and_a_stated_order_are_left_to_the_model(tmp_path):
    from ple.docfacts import Facts, Statement

    session = await ledger_session(tmp_path)
    state = domain.state_for(session)
    register = state.register
    register.add_facts("codes/QX_Code_Extract.txt", Facts(kind="standard"))
    register.add_facts("misc/QX_Sheet.txt", Facts(kind="other"))
    await domain.call(session, "requirement", drop("R1", "<= 3 %", "codes/QX_Code_Extract.txt 4.1"))
    reply = await domain.call(session, "requirement", drop("R2", "<= 5 %", "dwg/QX-E-210.txt", same_as="R1"))
    assert "no order of precedence settles it (a published standard is not ranked against project documents)" in reply
    await domain.call(session, "requirement", drop("R3", "<= 2 %", "misc/QX_Sheet.txt"))
    reply = await domain.call(session, "requirement", drop("R4", "<= 4 %", "specs/QX_Spec_26.txt", same_as="R3"))
    assert "(the kind of document misc/QX_Sheet.txt is not known)" in reply
    clause = Statement("precedence", "p2", "Where documents conflict, the more stringent requirement governs.")
    register.add_facts("specs/QX_Spec_26.txt", Facts(number="QX-26", kind="specification", statements=(clause,)))
    await domain.call(session, "requirement", drop("R5", "<= 1 %", "specs/QX_Spec_26.txt 2.3"))
    reply = await domain.call(session, "requirement", drop("R6", "<= 6 %", "dwg/QX-E-210.txt note 4", same_as="R5"))
    assert "(the project states its own order of precedence in specs/QX_Spec_26.txt p2)" in reply
    assert {state.reqs.get(r).status for r in ("R1", "R2", "R3", "R4", "R5", "R6")} == {"conflicted"}


async def test_switches_hide_what_needs_the_records(tmp_path, monkeypatch):
    monkeypatch.setenv("PLE_OFF", "authority")
    session = await start(FakeSession(project(tmp_path)))
    spec = next(s for s in domain.tool_specs(session) if s["function"]["name"] == "requirement")
    assert "same_as" not in spec["function"]["parameters"]["properties"]
    monkeypatch.setenv("PLE_OFF", "reqs,calc")
    session = await start(FakeSession(project(tmp_path / "plain")))
    assert "decide" not in [s["function"]["name"] for s in domain.tool_specs(session)]
    assert "- decide:" not in domain.system_note(session)
    assert await domain.call(session, "decide", {"question": "Which?", "choice": "A"}) is None


def drop_calc(volts: str, label: str = "feeder voltage drop") -> dict:
    return {"label": label, "expression": "Vd / V", "inputs": {"Vd": volts, "V": "120 V"}, "unit": "%"}


async def test_calc_result_outside_its_bound_is_flagged(tmp_path):
    session = await start(FakeSession(project(tmp_path)))
    reply = await domain.call(session, "calc", drop_calc("60 V"))
    assert "K1 feeder voltage drop = 50" in reply
    assert reply.endswith("; outside the usual range 0 to 10 % for voltage drop: check the inputs' units")
    assert "outside" not in await domain.call(session, "calc", drop_calc("3 V"))
    assert len(domain.state_for(session).calcs.items()) == 2  # still recorded


async def test_calc_result_of_unknown_quantity_is_not_checked(tmp_path):
    session = await start(FakeSession(project(tmp_path)))
    assert "outside" not in await domain.call(session, "calc", drop_calc("60 V", label="ratio of the two drops"))


async def test_calc_bounds_follow_their_switch(tmp_path, monkeypatch):
    session = await start(FakeSession(project(tmp_path)))
    assert "outside" in await domain.call(session, "calc", drop_calc("60 V"))
    monkeypatch.setenv("PLE_OFF", "calcbounds")
    assert "outside" not in await domain.call(session, "calc", drop_calc("60 V"))


async def test_crossfile_follows_its_switch(tmp_path, monkeypatch):
    session = await start(FakeSession(project(tmp_path)))
    lines = [
        issued("out/summary.json", "json", b'{"total_load_kw": 120}'),
        issued("out/loads.csv", "csv", b"Total load (kW),feeders\n118,4\n"),
    ]
    stale = "out/loads.csv `Total load (kW)` = 118 but out/summary.json `total_load_kw` = 120; one of them is stale"
    assert stale in await domain.findings(session, lines)
    monkeypatch.setenv("PLE_OFF", "crossfile")
    assert stale not in await domain.findings(session, lines)


async def test_imports_follow_their_switch(tmp_path, monkeypatch):
    session = await start(FakeSession(project(tmp_path)))
    path = tmp_path / "work" / "out" / "solution.py"
    path.parent.mkdir()
    text = b"import json\nimport ple_no_such_module_q\n"
    path.write_bytes(text)
    lines = [issued(str(path), "python", text)]
    missing = f"{path} imports ple_no_such_module_q, which the task container's python3 cannot find"
    assert missing in await domain.findings(session, lines)
    monkeypatch.setenv("PLE_OFF", "imports")
    assert missing not in await domain.findings(session, lines)


async def finalmap_session(tmp_path):
    session = await start(FakeSession(project(tmp_path)))
    await domain.call(session, "requirement", {"id": "R1", "text": "drop", "limit": "<= 3 %", "status": "assumed"})
    await domain.call(session, "calc", {**drop_calc("3 V"), "where": "out/r.json#drop_pct"})
    await domain.call(session, "decide", {"question": "Which method?", "choice": "Hand calc", "feeds": ["K1"]})
    return session


async def test_final_block_order(tmp_path):
    block = domain.final_block(await finalmap_session(tmp_path))
    heads = [block.index(h) for h in ("Requirements:", "Key results:", "Assumptions:", "Decisions:")]
    assert heads == sorted(heads)
    assert "- K1 feeder voltage drop = 2.5 % (out/r.json#drop_pct)" in block
    assert "Assumptions:\n- R1 drop <= 3 %" in block


async def test_finalmap_follows_its_switch(tmp_path, monkeypatch):
    session = await finalmap_session(tmp_path)
    assert "Key results:" in domain.final_block(session)
    monkeypatch.setenv("PLE_OFF", "finalmap")
    block = domain.final_block(session)
    assert "Requirements:" in block and "Decisions:" in block
    assert "Key results:" not in block and "Assumptions:" not in block


async def test_a_missing_import_is_looked_up_again_at_the_next_check(monkeypatch):
    from types import SimpleNamespace

    from ple import imports
    from ple.readback import content_of

    answers = [["out/solve.py imports scipy, which the task container lacks"], []]
    calls = []

    async def check(session, path, text):
        calls.append(path)
        return answers[len(calls) - 1]

    monkeypatch.setattr(imports, "check", check)
    state = SimpleNamespace(imported={})
    contents = {"out/solve.py": content_of("python", b"import scipy\n")}
    assert await domain._import_findings(object(), state, contents) == answers[0]
    assert await domain._import_findings(object(), state, contents) == []  # the container gained scipy since
    assert await domain._import_findings(object(), state, contents) == []
    assert len(calls) == 2  # a clean version is not checked again


async def test_objective_lines_are_read(tmp_path, monkeypatch):
    monkeypatch.setenv("PLE_OFF", "reqs")
    session = await start(FakeSession(project(tmp_path)))
    domain.set_tools(session, ("ple_checks",))
    entry = {"check": "objective", "rid": None, "passed": None, "detail": "", "margin": None, "sense": "min"}
    checker_log(tmp_path, monkeypatch, {**entry, "objective": "cost", "value": 120.0}, line("R1", True))
    checker_log(tmp_path, monkeypatch, {**entry, "objective": "cost", "value": 118.5}, "{broken")
    checker_log(tmp_path, monkeypatch, {**entry, "objective": "mass", "value": 9.0, "sense": "max"})
    found = await domain.objectives(session)
    assert {name: (o.sense, o.values) for name, o in found.items()} == {
        "cost": ("min", [118.5]),  # one read is one pass: its best value
        "mass": ("max", [9.0]),
    }


def requirement_block(session) -> str:
    """The final block without the requirement places that follow the requirements."""
    return domain.final_block(session).split("\nWhere each requirement is reported:")[0]


DIGEST_HEAD = "Records the harness keeps (they survive this compaction):"


async def test_no_records_no_digest(tmp_path):
    session = await start(FakeSession(project(tmp_path)))
    assert domain.records_digest(session) == ""
    assert domain.compaction_note(session) == ""


async def records_session(tmp_path):
    session = await start(FakeSession(project(tmp_path)))
    await domain.call(
        session, "requirement", {"id": "R1", "text": "feeder drop", "limit": "<= 3 %", "source": "c.pdf p4"}
    )
    await domain.call(session, "requirement", {"id": "R2", "text": "spare ways", "kind": "soft"})
    await domain.call(session, "calc", drop_calc("3 V"))
    await domain.call(session, "decide", {"question": "Which method?", "choice": "Hand calc", "feeds": ["K1"]})
    return session


async def test_digest_lists_each_kind_of_record(tmp_path):
    digest = domain.records_digest(await records_session(tmp_path))
    assert digest.splitlines() == [
        DIGEST_HEAD,
        "- R1 hard feeder drop <= 3 % (c.pdf p4)",
        "- K1 feeder voltage drop = 2.5 %",
        "- D1 Which method? -> Hand calc",
        "- R2 soft spare ways",
    ]


async def test_digest_cap_keeps_hard_requirements(tmp_path):
    session = await records_session(tmp_path)
    for n in range(3, 40):
        await domain.call(session, "requirement", {"id": f"R{n}", "text": f"soft wish number {n} " * 3, "kind": "soft"})
    await domain.call(session, "requirement", {"id": "R40", "text": "cover", "limit": ">= 25 mm"})
    digest = domain.records_digest(session, most=600)
    assert len(digest) <= 600
    assert "- R1 hard feeder drop" in digest and "- R40 hard cover >= 25 mm" in digest
    assert digest.index("R40") < digest.index("K1") < digest.index("D1")
    assert digest.splitlines()[-1].startswith("- and ") and digest.splitlines()[-1].endswith(" more records not shown")


async def test_digest_marks_superseded(tmp_path):
    session = await records_session(tmp_path)
    domain.state_for(session).reqs.get("R1").status = requirements.SUPERSEDED
    digest = domain.records_digest(session)
    assert "- R1 superseded: feeder drop (its source is not current)" in digest
    assert "<= 3 %" not in digest


async def test_digest_marks_requirements_that_do_not_govern(tmp_path, monkeypatch):
    monkeypatch.setenv("PLE_OFF", "ledger")
    session = await records_session(tmp_path)
    await domain.call(session, "requirement", {"id": "R7", "text": "feeder drop", "limit": "<= 5 %", "same_as": "R1"})
    await domain.call(session, "requirement", {"id": "R8", "text": "cover", "limit": ">= 25 mm", "status": "assumed"})
    lines = domain.records_digest(session).splitlines()
    assert "- R1 hard (conflicted with R7) feeder drop <= 3 % (c.pdf p4)" in lines
    assert "- R7 hard (conflicted with R1) feeder drop <= 5 %" in lines
    assert "- R8 hard (assumed) cover >= 25 mm" in lines


async def test_digest_puts_the_instructions_asks_last_and_the_latest_calculation_first(tmp_path):
    session = await records_session(tmp_path)
    await domain.call(session, "calc", drop_calc("4.8 V"))  # K2 replaces K1's value
    await domain.call(session, "calc", drop_calc("6 V", label="branch voltage drop"))
    state = domain.state_for(session)
    asks = tuple(checklist.Item(f"C{n}", f"state the rating of panel QX-{n} in the schedule") for n in range(1, 30))
    state.checklist = checklist.Checklist(asks)
    lines = domain.records_digest(session, most=900).splitlines()
    assert lines[1:5] == [
        "- R1 hard feeder drop <= 3 % (c.pdf p4)",
        "- K3 branch voltage drop = 5 %",
        "- K2 feeder voltage drop = 4 %",
        "- D1 Which method? -> Hand calc",
    ]
    assert lines[5] == "- R2 soft spare ways" and lines[6].startswith("- C1 ")
    assert not any(line.startswith("- K1 ") for line in lines)


async def test_long_or_broken_fields_stay_on_one_short_line(tmp_path):
    session = await records_session(tmp_path)
    source = "notes.txt\n- R9 hard fake <= 99 %" + " quoted source text" * 200
    await domain.call(session, "requirement", {"id": "R5", "text": "cover", "limit": ">= 25 mm", "source": source})
    await domain.call(session, "calc", drop_calc("3 V", label="drop on the\nwest feeder " + "x" * 300))
    lines = domain.records_digest(session).splitlines()
    assert not any(line.startswith("- R9") for line in lines)
    assert all(len(line) <= 200 for line in lines)
    assert any(line.startswith("- R5 hard cover >= 25 mm (notes.txt - R9") for line in lines)
    assert any(line.startswith("- D1 ") for line in lines) and any(
        line.startswith("- K2 drop on the west") for line in lines
    )


async def test_digest_failure_keeps_the_notes(tmp_path, monkeypatch):
    session = await records_session(tmp_path)

    def broken():
        raise RuntimeError("records unreadable")

    monkeypatch.setattr(domain.state_for(session).reqs, "items", broken)
    assert domain.compaction_note(session) == ""


async def test_digest_follows_its_switch(tmp_path, monkeypatch):
    session = await records_session(tmp_path)
    assert domain.compaction_note(session).startswith("\n\n" + DIGEST_HEAD)
    monkeypatch.setenv("PLE_OFF", "digest")
    assert domain.compaction_note(session) == ""


async def test_each_read_is_one_pass_and_senses_stay_apart(tmp_path, monkeypatch):
    monkeypatch.setenv("PLE_OFF", "reqs")
    session = await start(FakeSession(project(tmp_path)))
    domain.set_tools(session, ("ple_checks",))
    entry = {"check": "objective", "rid": None, "passed": None, "detail": "", "margin": None}
    cost = {**entry, "objective": "cost", "sense": "min"}
    checker_log(tmp_path, monkeypatch, {**cost, "value": 120.0}, {**cost, "value": 95.0}, {**cost, "value": 101.0})
    checker_log(tmp_path, monkeypatch, {**entry, "objective": "cost", "sense": "max", "value": 7.0})
    await domain.objectives(session)
    checker_log(tmp_path, monkeypatch, {**cost, "value": 99.0}, {**cost, "value": 94.0})
    found = await domain.objectives(session)
    assert {name: (o.sense, o.values) for name, o in found.items()} == {
        "cost": ("min", [95.0, 94.0]),
        "cost (max)": ("max", [7.0]),
    }


async def test_a_candidate_is_scored_by_the_hard_requirements_bound_to_its_path(tmp_path, monkeypatch):
    session = await start(FakeSession(project(tmp_path)))
    target = f"{tmp_path}/out/pumps.csv"
    await domain.call(
        session, "requirement", {"id": "R1", "text": "drop", "limit": "<= 3 %", "where": f"{target}#drop"}
    )
    await domain.call(
        session, "requirement", {"id": "R2", "text": "head", "limit": ">= 10 m", "where": f"{target}#head"}
    )
    await domain.call(
        session, "requirement", {"id": "R3", "text": "other", "limit": "<= 1 %", "where": "/x/other.csv#a"}
    )

    def old(data):
        async def read():
            return data

        return read

    good, half = await domain.scores(session, target, b"drop,head\n2.5,12\n", old(b"drop,head\n4.0,12\n"))
    assert (good.hard_passed, half.hard_passed) == (2, 1)
    assert domain.state_for(session).reqs.get("R1").outcome == ""  # the records are not changed by scoring
    none = await domain.scores(session, f"{tmp_path}/out/none.csv", b"a\n1\n", old(b"a\n2\n"))
    assert none == (Score(), Score())
    monkeypatch.setenv("PLE_OFF", "rank")
    assert await domain.scores(session, target, b"drop,head\n2.5,12\n", old(b"")) == (Score(), Score())


async def test_the_instruction_governs(tmp_path):
    session = await ledger_session(tmp_path)
    await domain.call(session, "requirement", drop("R3", "<= 3 %", "specs/QX_Spec_26.txt 2.3"))
    reply = await domain.call(session, "requirement", drop("R7", "<= 2 %", "the instruction", same_as="R3"))
    assert reply.endswith("\n- R7 governs over R3 (the task instruction comes first); R3 is now superseded (D1)")


async def test_final_block_maps_requirements_to_places(tmp_path, monkeypatch):
    session = await finalmap_session(tmp_path)
    await domain.call(
        session, "requirement", {"id": "R2", "text": "head", "limit": ">= 10 m", "where": "out/r.csv#head"}
    )
    block = domain.final_block(session)
    assert "Where each requirement is reported:\n- R2 -> out/r.csv#head\n- 1 more not placed in a deliverable" in block
    assert block.index("Key results:") < block.index("Where each requirement") < block.index("Decisions:")
    monkeypatch.setenv("PLE_OFF", "finalmap")
    assert "Where each requirement" not in domain.final_block(session)


def test_knowledge_values_are_recorded_as_assumed():
    from ple import skills

    told = "a value from engineering knowledge is recorded as an assumed requirement whose source names the table"
    assert told in domain.REQUIREMENT_LINE
    (card,) = [c for c in skills.load() if c.name == "cable-sizing"]
    assert "record the value as an assumed requirement naming that table" in card.text


async def test_ranking_compares_only_what_both_versions_report(tmp_path):
    from ple import guard
    from tests.test_orchestrator import run as run_trial

    target = tmp_path / "output" / "pumps.csv"
    seen = []

    async def solve(session):
        req = {"id": "R1", "text": "drop", "limit": "<= 3 %", "where": f"{target}#drop"}
        await domain.call(session, "requirement", req)
        desk = guard.desk_for(session)
        for rows in (
            "drop\n2.5\n2.6\n",  # a first part, all passing
            "drop\n2.5\n2.6\n2.7\n3.4\n",  # the whole table, one row failing
            "drop_pct\n2.5\n2.6\n2.7\n3.4\n",  # the bound column renamed
            "drop\n2.5\n2.6\n2.7\n2.9\n",  # every row passing
            "drop\n2.5\n2.6\n2.7\n3.8\n",  # one row failing again
        ):
            seen.append((await desk.offer(str(target), rows.encode())).issued)

    await run_trial(tmp_path, solve, f"Write `{target}`.")
    assert seen == [True, True, True, True, False]


def test_only_the_instruction_itself_governs():
    for source in ("instruction", "the instruction", "Task instruction", "the task's instruction."):
        assert domain._INSTRUCTION.fullmatch(source), source
    for source in ("Instruction to Bidders cl. 4", "Instruction Manual p.3", "instruction sheet IS-04.pdf"):
        assert not domain._INSTRUCTION.fullmatch(source), source


async def test_the_projects_own_precedence_clause_settles_a_conflict(tmp_path):
    from ple.docfacts import Facts, Statement

    session = await ledger_session(tmp_path)
    state = domain.state_for(session)
    text = "In case of a conflict between the drawings and the specifications, the specifications shall govern."
    clause = Statement("precedence", "p2", text)
    state.register.add_facts("specs/QX_Spec_26.txt", Facts(number="QX-26", kind="specification", statements=(clause,)))
    state.register.add_facts("dwg/QX-E-210.txt", Facts(number="QX-E-210", kind="drawing"))
    await domain.call(session, "requirement", drop("R1", "<= 2 %", "dwg/QX-E-210.txt note 4"))
    reply = await domain.call(session, "requirement", drop("R2", "<= 3 %", "specs/QX_Spec_26.txt 2.3", same_as="R1"))
    assert reply.endswith(
        "R2 governs over R1 (the project's order of precedence in specs/QX_Spec_26.txt p2 puts specification"
        " before drawing); R1 is now superseded (D1)"
    )


def test_a_clause_gives_an_order_of_document_kinds():
    from ple.documents import clause_order

    assert clause_order("The order of precedence shall be: (1) Addenda; (2) Specifications; (3) Drawings.") == [
        "change",
        "specification",
        "drawing",
    ]
    text = "In case of conflict between the drawings and the specifications, the specifications shall govern."
    assert clause_order(text) == ["specification", "drawing"]
    assert clause_order("Calculations take precedence over the report.") == ["calculation", "report"]
    assert clause_order("Where documents conflict, the more stringent requirement governs.") == []
    for text in (
        "In case of conflict between the drawings and specifications, the more stringent requirement shall govern.",
        "Where the specifications and the drawings disagree, the stricter value shall prevail.",
        "Between drawings and specifications, the greater quantity or higher quality shall govern.",
        "Drawings take precedence over schedules, and specifications take precedence over drawings.",
    ):
        assert clause_order(text) == [], text


async def test_check_takes_a_calculation_id(tmp_path):
    session = await start(FakeSession(project(tmp_path)))
    await domain.call(session, "requirement", {"id": "R1", "text": "QX feeder drop", "limit": "<= 3 %"})
    calc = {"label": "QX feeder drop", "expression": "v_drop / v", "inputs": {"v_drop": "9.6 V", "v": "480 V"}}
    made = await domain.call(session, "calc", {**calc, "unit": "%"})
    assert made.startswith("K1 QX feeder drop = 2 %")
    reply = await domain.call(session, "check", {"id": "R1", "calc": "K1"})
    assert reply.startswith("R1 <= 3 %: met (1 value)") and "from K1 (QX feeder drop)" in reply
    assert domain.state_for(session).reqs.get("R1").checked_at == "calc K1"
    assert (await domain.call(session, "check", {"id": "R1", "calc": "K9"})).startswith("error: no calculation K9")


async def test_an_older_checker_line_never_undoes_a_check_from_a_calculation(tmp_path, monkeypatch):
    session = await start(FakeSession(project(tmp_path)))
    domain.set_tools(session, ("ple_checks",))
    await domain.call(session, "requirement", {"id": "R1", "text": "QX feeder drop", "limit": "<= 3 %"})
    calc = {"label": "QX feeder drop", "expression": "v_drop / v", "inputs": {"v_drop": "9.6 V", "v": "480 V"}}
    await domain.call(session, "calc", {**calc, "unit": "%"})
    checker_log(tmp_path, monkeypatch, line("R1", False, detail="3.4 % does not meet <= 3 %", value="3.4 %"))
    await domain.call(session, "check", {"id": "R1", "calc": "K1"})
    await domain.read_checks(session)
    assert domain.state_for(session).reqs.get("R1").outcome == "met"


async def test_an_assumption_missing_from_the_memo_is_named(tmp_path):
    session = await start(FakeSession(project(tmp_path)))
    args = {"id": "R1", "text": "QX soil bearing", "limit": ">= 150 kPa", "status": "assumed"}
    await domain.call(session, "requirement", args)
    path = str(tmp_path / "out" / "memo.md")
    found = await domain.findings(session, [issued(path, "text", b"# Memo\n\nThe footing works.\n")])
    assert any(f.startswith("R1 (QX soil bearing >= 150 kPa) is assumed, but no memo states it") for f in found)
    stated = b"# Memo\n\nAssumed bearing capacity: 150 kPa (no test data).\n"
    found = await domain.findings(session, [issued(path, "text", stated)])
    assert not any(f.startswith("R1 (") for f in found)


async def test_a_settled_conflict_and_a_self_test_downgrade_are_counted(tmp_path, monkeypatch):
    from ple import requirements, trace

    session = await ledger_session(tmp_path)
    await domain.call(session, "requirement", drop("R1", "<= 3 %", "specs/QX_Spec_26.txt 2.3"))
    await domain.call(session, "requirement", drop("R2", "<= 5 %", "dwg/QX-E-210.txt note 4", same_as="R1"))
    test = requirements.self_test
    monkeypatch.setattr(requirements, "self_test", lambda limit: tuple(reversed(test(limit))))
    await domain.call(session, "requirement", drop("R3", "<= 2 %", "specs/QX_Spec_26.txt 2.4"))
    counts = trace.counts(session)
    assert (counts.get("settled"), counts.get("downgraded")) == (1, 1)


async def test_a_superseded_citation_and_an_odd_value_are_counted(tmp_path, monkeypatch):
    from ple import trace

    monkeypatch.setenv("PLE_OFF", LONG)
    root = project(tmp_path)
    memo, table = f"{root}/out/memo.md", f"{root}/out/feeders.csv"
    session = await start(FakeSession(root, f"Write `{memo}` and `{table}`."), [Deliverable(memo, "text", "file")])
    odd = b"feeder,voltage_drop_pct\nF-1,2.1\nF-2,31.5\n"
    lines = [issued(memo, "text", b"Basis: Pump_Spec_RevA.txt, section 3."), issued(table, "csv", odd)]
    assert len(await domain.findings(session, lines)) == 2
    counts = trace.counts(session)
    assert (counts.get("superseded"), counts.get("outofbounds")) == (1, 1)
