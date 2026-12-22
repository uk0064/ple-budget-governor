"""The manifest's entries at the end of a trial, and large images a grader would receive unasked."""

import json

from ple import actions, guard
from tests.test_orchestrator import run

APP = [{"name": "apps", "url": "http://127.0.0.1:9/mcp/"}]


def instruction(out):
    return (
        f"Write `{out / 'a.csv'}`, `{out / 'b.json'}` and `{out / 'c.md'}`.\n\n"
        "Upload the QX list to the Reports folder in Nextcloud."
    )


async def entries_of(tmp_path):
    out, seen = tmp_path / "output", {}

    async def solve(session):
        session.mcp_servers = APP
        (out / "a.csv").write_text("feeder,amps\nF1,40\n")
        await guard.desk_for(session).offer(str(out / "b.json"), b'{"feeder": 1}')
        actions.called(session, {"name": "upload_file"}, "uploaded")
        seen["entries"] = await guard.manifest_entries(session)

    result = await run(tmp_path, solve, instruction(out))
    return out, seen, result


async def test_manifest_entries_carry_status_and_actions(tmp_path):
    out, seen, result = await entries_of(tmp_path)
    files = {e["path"]: e for e in seen["entries"] if "path" in e}
    assert [files[str(out / n)]["status"] for n in ("a.csv", "b.json", "c.md")] == ["written", "issued", "stub"]
    assert files[str(out / "b.json")]["format"] == "json" and all(e["required"] for e in files.values())
    assert files[str(out / "a.csv")]["validation"] == "not checked"
    done = [e for e in seen["entries"] if "action" in e]
    assert done == [
        {"action": "Upload the QX list to the Reports folder in Nextcloud.", "status": "done", "by": "upload_file"}
    ]
    logged = [json.loads(line.split("ple: manifest: ", 1)[1]) for line in result.logs if "ple: manifest: " in line]
    assert {e.get("path") or e.get("action"): e["status"] for e in logged} == {
        str(out / "a.csv"): "written",
        str(out / "b.json"): "issued",
        str(out / "c.md"): "stub",
        "Upload the QX list to the Reports folder in Nextcloud.": "done",
    }
    assert all(e["validation"] == "parses" for e in logged if e.get("path", "").endswith((".csv", ".json")))


async def test_manifestlog_off_logs_no_entries(tmp_path, monkeypatch):
    monkeypatch.setenv("PLE_OFF", "manifestlog")
    _, _, result = await entries_of(tmp_path)
    assert not any("ple: manifest: " in line for line in result.logs)


async def image_note(tmp_path, named):
    out, seen = tmp_path / "output", {}
    names = "`" + str(out / "report.md") + "`" + (f" and `{out / 'site.png'}`" if named else "")

    async def solve(session):
        (out / "report.md").write_text("# QX report\nAll feeders pass.\n")
        (out / "site.png").write_bytes(b"\x89PNG\r\n\x1a\n" + b"\0" * 3_000_000)
        (out / "small.png").write_bytes(b"\x89PNG\r\n\x1a\n" + b"\0" * 1000)
        seen["note"] = await guard.check_note(session, coverage=False) or ""

    await run(tmp_path, solve, f"Write {names}.")
    return out, seen["note"]


async def test_a_large_unnamed_image_in_a_deliverable_folder_is_reported(tmp_path):
    out, note = await image_note(tmp_path, named=False)
    assert f"{out / 'site.png'} (3.0 MB)" in note and "small.png" not in note


async def test_a_named_image_is_not_reported(tmp_path):
    _, note = await image_note(tmp_path, named=True)
    assert "site.png (3.0 MB)" not in note


async def test_lean_off_reports_no_images(tmp_path, monkeypatch):
    monkeypatch.setenv("PLE_OFF", "lean")
    _, note = await image_note(tmp_path, named=False)
    assert "site.png" not in note


async def test_an_image_whose_size_cannot_be_read_does_not_end_the_check(tmp_path, monkeypatch):
    from ple.container import probe

    async def failing(session, path):
        if path.endswith(".png"):
            raise RuntimeError("container went away")
        return await probe(session, path)

    monkeypatch.setattr(guard, "probe", failing)
    out, note = await image_note(tmp_path, named=False)
    assert f"does not name: {out / 'site.png'}. A grader" in note


def logged_entries(result):
    return [json.loads(line.split("ple: manifest: ", 1)[1]) for line in result.logs if "ple: manifest: " in line]


async def test_an_optional_deliverable_is_logged_as_not_required(tmp_path):
    out = tmp_path / "output"

    async def solve(session):
        (out / "a.csv").write_text("feeder,amps\nF1,40\n")

    text = f"Write `{out / 'a.csv'}`. You may write `{out / 'qx_notes.md'}` with open questions."
    result = await run(tmp_path, solve, text)
    required = {e["path"]: e["required"] for e in logged_entries(result)}
    assert required == {str(out / "a.csv"): True, str(out / "qx_notes.md"): False}


async def test_the_manifest_is_logged_when_time_is_up(tmp_path):
    import asyncio

    from tests.test_guard import run as guarded_run

    out = tmp_path / "output"

    async def solve(session):
        await guard.desk_for(session).offer(str(out / "a.csv"), b"x\n1\n")
        await asyncio.sleep(3600)

    result = await guarded_run(tmp_path, solve, f"Write `{out / 'a.csv'}`.", agent_timeout_sec=3, cancel_grace_sec=10.0)
    assert "stopped early: time is up" in result.final_message
    assert {e["path"]: e["status"] for e in logged_entries(result)} == {str(out / "a.csv"): "issued"}


async def test_the_records_and_flagged_documents_are_logged_at_the_end(tmp_path):
    from ple import domain

    for name, text in (("QX_Spec_RevA.txt", "flow 100 gpm"), ("QX_Spec_RevB.txt", "flow 120 gpm")):
        (tmp_path / "specs").mkdir(exist_ok=True)
        (tmp_path / "specs" / name).write_text(text)
    out = tmp_path / "output"

    async def solve(session):
        (out / "a.csv").write_text("pump,flow\nP-1,120\n")
        req = {"id": "R1", "text": "QX pump flow", "limit": ">= 120 gpm", "source": "specs/QX_Spec_RevB.txt"}
        await domain.call(session, "requirement", req)

    result = await run(tmp_path, solve, f"Write `{out / 'a.csv'}`.")
    entries = {kind: [] for kind in ("record", "flagged")}
    for line in result.logs:
        for kind, found in entries.items():
            if f"ple: {kind}: " in line:
                found.append(json.loads(line.split(f"ple: {kind}: ", 1)[1]))
    assert [(e["id"], e["kind"], e["limit"]) for e in entries["record"]] == [("R1", "hard", ">= 120 gpm")]
    assert [e["path"] for e in entries["flagged"]] == ["specs/QX_Spec_RevA.txt"]


async def test_a_long_record_still_logs_a_line_that_parses(tmp_path):
    from ple import domain

    out = tmp_path / "output"
    source = "specs/" + "QX_Ñ_" * 80 + ".txt p4"
    text = 'QX pump flow "rated" ' + "é" * 300

    async def solve(session):
        (out / "a.csv").write_text("pump,flow\nP-1,120\n")
        await domain.call(session, "requirement", {"id": "R1", "text": text, "limit": ">= 120 gpm", "source": source})

    result = await run(tmp_path, solve, f"Write `{out / 'a.csv'}`.")
    lines = [line.split("ple: record: ", 1)[1] for line in result.logs if "ple: record: " in line]
    assert len(lines) == 1 and len(lines[0]) <= 600
    entry = json.loads(lines[0])
    assert entry["id"] == "R1" and entry["limit"] == ">= 120 gpm" and entry["source"].startswith("specs/QX_")
