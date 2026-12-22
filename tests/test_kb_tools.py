"""The kb tools: search, read, tables and page images over the project index."""

import asyncio
import base64
import json
import os

import pytest

from ple import documents, kb
from ple.manifest import Manifest
from ple.workers import Workers
from tests import digest_files as files
from tests.container import SandboxContainer

FLASH, NO_IMAGES = "gemini-3.8-flash", "gemini-4-neon"


class FakeSession(SandboxContainer):
    def __init__(self, root, instruction="Write the report."):
        super().__init__(root)
        self.root = root
        self.workdir = str(root)
        self.instruction = instruction


def project(tmp_path, extra=None):
    root = tmp_path / "work"
    (root / "project").mkdir(parents=True)
    pages = ["General notes on submittals.", "Voltage drop shall not exceed 3 percent.", "Grounding per NEC 250."]
    (root / "project" / "spec.pdf").write_bytes(files.vector_pdf(pages))
    (root / "project" / "loads.xlsx").write_bytes(
        files.xlsx_sheets({"Loads": [["Tag", "kW"], ["P-1", 15], ["F-2", 4]]})
    )
    for name, data in (extra or {}).items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_bytes(data)
    return root


@pytest.fixture
async def ready(tmp_path, monkeypatch):
    """A session whose project index is complete; closed after the test."""
    monkeypatch.setenv("MODEL_NAME", FLASH)
    sessions = []

    async def make(extra=None, wait=True, register=False):
        root = project(tmp_path, extra)
        session = FakeSession(root)
        files_ = [str(p) for p in root.rglob("*") if p.is_file()]
        reg = documents.build(str(root), files_) if register else None
        await kb.intake(session, Manifest(session.workdir, []), Workers(), register=reg)
        if wait:
            await asyncio.wait_for(asyncio.shield(kb.state_for(session).task), 120)
        sessions.append(session)
        return session

    yield make
    for session in sessions:
        await kb.close(session)


async def test_search_answer_lines(ready):
    session = await ready()
    answer = await kb.call(session, "kb_search", {"query": "voltage drop"})
    first = answer.splitlines()[0]
    assert first.startswith("project/spec.pdf p2 [vector] ")
    assert "oltage" in first
    assert "Indexing continues" not in answer


async def test_read_lists_parts_then_reads_range(ready):
    session = await ready()
    listing = await kb.call(session, "kb_read", {"path": "project/spec.pdf"})
    assert "p1" in listing and "p3" in listing and "vector" in listing
    text = await kb.call(session, "kb_read", {"path": str(session.root / "project" / "spec.pdf"), "part": "p2-p3"})
    assert "== project/spec.pdf p2 (vector) ==" in text and "== project/spec.pdf p3 (vector) ==" in text
    assert "Voltage drop" in text and "NEC 250" in text and "submittals" not in text
    sheet = await kb.call(session, "kb_read", {"path": "project/loads.xlsx"})
    assert "Loads" in sheet and "tables:" in sheet


async def test_read_caps_parts_and_chars(ready, monkeypatch):
    many = files.vector_pdf([f"Page {n} words about cable trays." for n in range(1, 9)])
    session = await ready({"project/long.pdf": many})
    text = await kb.call(session, "kb_read", {"path": "project/long.pdf", "part": "p1-p8"})
    assert text.count("== project/long.pdf") == kb.MAX_READ_PARTS
    assert "p6" in text.splitlines()[-1]
    monkeypatch.setattr(kb, "MAX_READ_CHARS", 60)
    short = await kb.call(session, "kb_read", {"path": "project/long.pdf", "part": "p1-p3"})
    assert "cut at 60 characters" in short


async def test_table_csv_and_save_to(ready):
    session = await ready()
    answer = await kb.call(session, "kb_table", {"path": "project/loads.xlsx", "table": "Loads"})
    assert answer.splitlines()[:3] == ["Tag,kW", "P-1,15", "F-2,4"]
    target = session.root / "tables" / "loads.csv"
    saved = await kb.call(session, "kb_table", {"path": "project/loads.xlsx", "table": "Loads", "save_to": str(target)})
    assert target.read_text().splitlines() == ["Tag,kW", "P-1,15", "F-2,4"]
    assert str(target) in saved


async def test_table_found_on_demand(ready, monkeypatch):
    monkeypatch.setattr(kb, "TABLE_PAGES", 0)
    rows = [["Tag", "Load", "Amps"], ["P-1", "Pump", "40"], ["F-2", "Fan", "12"]]
    session = await ready({"project/schedule.pdf": files.table_pdf(rows)})
    assert not kb.state_for(session).index.tables("project/schedule.pdf")  # read only when asked for
    answer = await kb.call(session, "kb_table", {"path": "project/schedule.pdf", "table": "p1t1"})
    assert answer.splitlines()[1] == "P-1,Pump,40"


async def test_scanned_page_read_by_ocr_on_demand(ready, monkeypatch):
    monkeypatch.setattr(kb, "OCR_PAGES", 0)
    session = await ready({"project/scan.pdf": files.image_only_pdf(["PUMP P-101"])})
    text = await kb.call(session, "kb_read", {"path": "project/scan.pdf", "part": "p1"})
    assert "== project/scan.pdf p1 (ocr) ==" in text and "[OCR, inferred]" in text and "P-101" in text


JPEG = b"\xff\xd8\xff"


def image_of(part: dict) -> bytes:
    url = part["image_url"]["url"]
    assert url.startswith("data:image/jpeg;base64,")
    return base64.b64decode(url.split(",", 1)[1])


async def test_view_page_queues_jpeg(ready):
    session = await ready()
    answer = await kb.call(session, "kb_view_page", {"path": "project/spec.pdf", "page": 2})
    assert "page 2 of 3" in answer and not answer.startswith("error")
    images = kb.take_images(session)
    assert len(images) == 1 and images[0]["type"] == "image_url"
    assert image_of(images[0]).startswith(JPEG)
    assert kb.take_images(session) == []


async def test_view_image_file(ready):
    png, _ = files.text_png("PUMP P-101")
    session = await ready({"project/photo.png": png})
    answer = await kb.call(session, "kb_view_page", {"path": "project/photo.png"})
    assert not answer.startswith("error")
    assert image_of(kb.take_images(session)[0]).startswith(JPEG)


async def test_view_without_image_input_gives_text(ready, monkeypatch):
    session = await ready()
    monkeypatch.setenv("MODEL_NAME", NO_IMAGES)
    answer = await kb.call(session, "kb_view_page", {"path": "project/spec.pdf", "page": 2})
    assert "takes no images" in answer and "Voltage drop" in answer
    assert kb.take_images(session) == []


async def test_image_caps(ready, monkeypatch):
    session = await ready()
    view = {"path": "project/spec.pdf", "page": 1}
    for _ in range(kb.MAX_IMAGES_PER_TURN):
        assert not (await kb.call(session, "kb_view_page", view)).startswith("error")
    assert "per turn" in await kb.call(session, "kb_view_page", view)
    assert len(kb.take_images(session)) == kb.MAX_IMAGES_PER_TURN
    monkeypatch.setattr(kb, "MAX_IMAGES_PER_TRIAL", 3)
    assert not (await kb.call(session, "kb_view_page", view)).startswith("error")
    assert "limit" in await kb.call(session, "kb_view_page", view)


async def test_tools_before_digest_done(tmp_path, monkeypatch):
    monkeypatch.setattr(kb, "INTAKE_WAIT_SEC", 0.1)
    monkeypatch.setattr(kb, "DIGEST_TARGET", "tests.worker_targets:slow_digest")
    session = FakeSession(project(tmp_path))
    await kb.intake(session, Manifest(session.workdir, []), Workers())
    try:
        answer = await kb.call(session, "kb_search", {"query": "voltage"})
        assert "Indexing continues" in answer
        later = await kb.call(session, "kb_read", {"path": "project/spec.pdf"})
        assert "not digested yet" in later
    finally:
        await kb.close(session)


async def test_unknown_path_and_part_errors(ready):
    session = await ready()
    assert (await kb.call(session, "kb_read", {"path": "project/nope.pdf"})).startswith("error:")
    assert (await kb.call(session, "kb_read", {"path": "project/spec.pdf", "part": "p99"})).startswith("error:")
    assert (await kb.call(session, "kb_table", {"path": "project/loads.xlsx", "table": "Nope"})).startswith("error:")
    assert (await kb.call(session, "kb_view_page", {"path": "project/spec.pdf", "page": 9})).startswith("error:")
    assert (await kb.call(session, "kb_search", {"query": 5})).startswith("error:")
    assert await kb.call(session, "bash", {"command": "ls"}) is None


async def test_kb_off_offers_no_tools(tmp_path, monkeypatch):
    monkeypatch.setenv("PLE_OFF", "kb")
    session = FakeSession(project(tmp_path))
    await kb.intake(session, Manifest(session.workdir, []), Workers())
    assert kb.tool_specs(session) == [] and kb.system_note(session) == "" and kb.intake_note(session) == ""
    assert await kb.call(session, "kb_search", {"query": "x"}) is None


async def test_notes_name_the_tools_and_the_index(ready):
    session = await ready({"project/scan.pdf": files.image_only_pdf(["PUMP P-101"])})
    assert {s["function"]["name"] for s in kb.tool_specs(session)} == {
        "kb_search",
        "kb_read",
        "kb_table",
        "kb_refs",
        "kb_view_page",
        "kb_count",
    }
    note = kb.system_note(session)
    assert "kb_read" in note and "kb_search" in note and "kb_refs" in note and "inferred" in note
    intake = kb.intake_note(session)
    assert "Project index: 3 of 3 files digested" in intake and "project/scan.pdf" in intake


def test_image_token_fix():
    url = "data:image/png;base64," + "A" * 400_000
    message = {
        "role": "user",
        "content": [{"type": "text", "text": "Page images"}, {"type": "image_url", "image_url": {"url": url}}],
    }
    estimate = len(json.dumps(message)) // 4
    assert estimate + kb.image_token_fix([message]) < 2_000
    assert kb.image_token_fix([{"role": "tool", "content": "x" * 100}]) == 0


def test_responses_content_converts_image_parts():
    parts = [{"type": "text", "text": "Pages"}, {"type": "image_url", "image_url": {"url": "data:image/png;base64,AA"}}]
    assert kb.responses_content(parts) == [
        {"type": "input_text", "text": "Pages"},
        {"type": "input_image", "image_url": "data:image/png;base64,AA"},
    ]
    assert kb.responses_content("plain") == "plain"


async def test_view_after_eviction_and_with_a_long_name(ready, monkeypatch):
    long_name = "project/" + "Very_Long_Sheet_Name_" * 6 + "E-101.pdf"
    extra = {
        long_name: files.vector_pdf(["Panel LP-2A"]),
        "project/rev1/plan.pdf": files.vector_pdf(["Plan one"]),
        "project/rev2/plan.pdf": files.vector_pdf(["Plan two", "Plan two, sheet 2"]),
    }
    session = await ready(extra)
    state = kb.state_for(session)
    assert all(path.endswith(".pdf") for path in state.local.values())
    for rel in list(state.local):
        state.store._cached.pop(state.local[rel], None)
        os.unlink(state.local[rel])
    assert not (await kb.call(session, "kb_view_page", {"path": long_name})).startswith("error")
    assert not (await kb.call(session, "kb_view_page", {"path": "project/rev2/plan.pdf", "page": 2})).startswith(
        "error"
    )
    kb.take_images(session)
    assert "out of range" in await kb.call(session, "kb_view_page", {"path": "project/rev1/plan.pdf", "page": 2})


async def test_resident_images_are_capped(ready, monkeypatch):
    session = await ready()
    monkeypatch.setattr(kb, "MAX_RESIDENT_IMAGE_CHARS", 1)
    old = {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64,AAAA"}}
    messages = [{"role": "user", "content": [{"type": "text", "text": "Page images you asked for:"}, old]}]
    await kb.call(session, "kb_view_page", {"path": "project/spec.pdf", "page": 1})
    new = kb.take_images(session, messages)
    assert len(new) == 1
    assert messages[0]["content"][1] == {"type": "text", "text": kb.IMAGE_STUB}


async def test_ocr_failure_is_reported_once(ready, monkeypatch):
    monkeypatch.setattr(kb, "OCR_PAGES", 0)
    session = await ready({"project/scan.pdf": files.image_only_pdf(["PUMP P-101"])})
    monkeypatch.setattr(kb, "OCR_TARGET", "tests.worker_targets:boom")
    first = await kb.call(session, "kb_read", {"path": "project/scan.pdf", "part": "p1"})
    assert "OCR failed" in first
    again = await kb.call(session, "kb_read", {"path": "project/scan.pdf", "part": "p1"})
    assert "OCR failed earlier" in again


async def test_cut_table_says_how_much_was_read(ready):
    rows = "\n".join(["tag,kw"] + [f"P-{n},{n}" for n in range(2_100)]).encode()
    session = await ready({"project/big.csv": rows})
    answer = await kb.call(session, "kb_table", {"path": "project/big.csv", "table": "t1"})
    assert "the file has 2101 rows; the digest kept the first 2000" in answer
    listing = await kb.call(session, "kb_read", {"path": "project/big.csv"})
    assert "notes:" in listing and "cut at 2000 of 2101 rows" in listing


async def test_view_description_without_images(ready, monkeypatch):
    session = await ready()
    monkeypatch.setenv("MODEL_NAME", NO_IMAGES)
    view = next(s for s in kb.tool_specs(session) if s["function"]["name"] == "kb_view_page")
    assert "text" in view["function"]["description"] and "picture" not in view["function"]["description"]


async def test_hooks_never_raise(ready, monkeypatch):
    session = await ready()

    def broken():
        raise RuntimeError("database disk image is malformed")

    monkeypatch.setattr(kb.state_for(session).index, "docs", broken)
    assert kb.intake_note(session) == ""
    assert kb.system_note(session) and kb.tool_specs(session)


LIGHTING_C = "SHEET E-210 REV C 2030-04-01\nLIGHTING PLAN\nHall 4 lux target 300 lx. Hall 4 aisles: lux target 300 lx at the floor."
LIGHTING_D = "SHEET E-210 REV D 2030-11-02\nLIGHTING PLAN\nHall 4 lux target 350 lx."
SENT = (
    "Document Transmittal TR-031\n"
    "item document revision date status\n"
    "7 E-210 Lighting Plan C 2030-04-01 superseded - archive only\n"
    "8 E-210 Lighting Plan D 2030-11-02 issued for construction"
)
OLD, NEW, TR = (
    "project/E-210_Lighting.pdf",
    "project/new/E-210_Lighting_Plan.pdf",
    "project/admin/TR-031_Transmittal.pdf",
)
LISTED = f"{TR} lists E-210 rev C as superseded"


def lighting(extra=None):
    found = {OLD: [LIGHTING_C], NEW: [LIGHTING_D], TR: [SENT], **(extra or {})}
    return {rel: files.vector_pdf(pages) for rel, pages in found.items()}


async def test_search_marks_and_demotes_superseded(ready):
    session = await ready(lighting(), register=True)
    lines = (await kb.call(session, "kb_search", {"query": "hall 4 lux target"})).splitlines()
    assert lines[0].startswith(f"{NEW} p1 [vector]")
    old = [line for line in lines if line.startswith(OLD)]
    assert len(old) == 1 and old[0].startswith(f"{OLD} [not current: {LISTED}] p1 [vector]")


async def test_read_listing_shows_document_facts(ready):
    session = await ready(lighting(), register=True)
    old = (await kb.call(session, "kb_read", {"path": OLD})).splitlines()[1]
    assert old == (
        f"document: drawing E-210 rev C, 2030-04-01; not current ({LISTED}; older revision of E-210 (rev C; rev D"
        f" is {NEW}))"
    )
    new = (await kb.call(session, "kb_read", {"path": NEW})).splitlines()[1]
    assert new == f"document: drawing E-210 rev D, 2030-11-02; current ({TR} lists E-210 rev D as for construction)"


async def test_intake_note_has_document_control(ready):
    plan = {"project/A-201_Plan.pdf": ["SHEET A-201 REV B 2031-01-02\nSEE DETAIL 3/S-501 FOR THE PARAPET."]}
    session = await ready(lighting(plan), register=True)
    note = kb.intake_note(session)
    assert "What the documents themselves say" in note
    assert f"- {OLD}: not current ({LISTED}" in note
    assert "S-501 is called out (project/A-201_Plan.pdf p1: 3/S-501) but no project file defines it" in note
    assert "1 not current by document content" in kb.status_line(session)


async def test_docs_off_keeps_index_without_marks(ready, monkeypatch):
    monkeypatch.setenv("PLE_OFF", "docs")
    plan = {"project/A-201_Plan.pdf": ["SHEET A-201 REV B 2031-01-02\nSEE DETAIL 3/S-501 FOR THE PARAPET."]}
    session = await ready(lighting(plan), register=True)
    search = await kb.call(session, "kb_search", {"query": "hall 4 lux target"})
    assert OLD in search and "[not current" not in search
    assert "document:" not in await kb.call(session, "kb_read", {"path": OLD})
    note = kb.intake_note(session)
    assert "What the documents" not in note and "S-501" not in note
    assert "not current" not in kb.status_line(session)


async def test_kb_off_register_is_name_only(tmp_path, monkeypatch):
    monkeypatch.setenv("PLE_OFF", "kb,provenance")  # the source check builds the index on its own
    root = project(tmp_path, lighting())
    session = FakeSession(root)
    register = documents.build(str(root), [str(p) for p in root.rglob("*") if p.is_file()])
    await kb.intake(session, Manifest(session.workdir, []), Workers(), register=register)
    assert kb.state_for(session) is None and register.facts == {} and OLD not in register.flagged()


async def test_read_listing_shows_scale_ratio(ready):
    plan = files.vector_pdf(['FLOOR PLAN\nSCALE: 1/8" = 1\'-0"\nHall 4.'])
    session = await ready({"project/A-102_Plan.pdf": plan})
    listing = await kb.call(session, "kb_read", {"path": "project/A-102_Plan.pdf"})
    assert 'scale p1: SCALE: 1/8" = 1\u2019-0" (1:96)' in listing


async def test_a_requirement_from_an_ocr_page_is_inferred(tmp_path):
    import asyncio as aio

    from ple import domain
    from tests.test_orchestrator import run

    (tmp_path / "project").mkdir()
    (tmp_path / "project" / "scan.pdf").write_bytes(files.image_only_pdf(["PUMP P-101 HEAD 120 FT"]))
    (tmp_path / "project" / "spec.pdf").write_bytes(files.vector_pdf(["Head shall be at least 100 ft."]))
    seen = {}

    async def solve(session):
        await aio.wait_for(aio.shield(kb.state_for(session).task), 120)
        ask = {"text": "pump head", "limit": ">= 100 ft"}
        seen["ocr"] = await domain.call(session, "requirement", {"id": "R1", **ask, "source": "project/scan.pdf p1"})
        seen["vector"] = await domain.call(session, "requirement", {"id": "R2", **ask, "source": "project/spec.pdf p1"})
        reqs = domain.state_for(session).reqs
        seen["status"] = (reqs.get("R1").status, reqs.get("R2").status)

    await run(tmp_path, solve, f"Check the QX pump head and write `{tmp_path / 'output' / 'pump.md'}`.")
    assert seen["status"] == ("inferred", "confirmed")
    assert "project/scan.pdf p1 was read by OCR" in seen["ocr"] and "OCR" not in seen["vector"]


async def test_an_ocr_requirement_is_confirmed_once_its_page_was_viewed(tmp_path, monkeypatch):
    import asyncio as aio

    monkeypatch.setenv("MODEL_NAME", FLASH)  # a model that sees page images

    from ple import domain
    from tests.test_orchestrator import run

    (tmp_path / "project").mkdir()
    (tmp_path / "project" / "scan.pdf").write_bytes(files.image_only_pdf(["PUMP P-101 HEAD 120 FT"]))
    seen = {}

    async def solve(session):
        await aio.wait_for(aio.shield(kb.state_for(session).task), 120)
        ask = {"id": "R1", "text": "pump head", "limit": ">= 100 ft", "source": "project/scan.pdf p1"}
        await domain.call(session, "requirement", ask)
        await domain.call(session, "requirement", ask)
        seen["unviewed"] = domain.state_for(session).reqs.get("R1").status
        seen["view"] = await kb.call(session, "kb_view_page", {"path": "project/scan.pdf", "page": 1})
        seen["again"] = await domain.call(session, "requirement", ask)
        seen["viewed"] = domain.state_for(session).reqs.get("R1").status

    await run(tmp_path, solve, f"Check the QX pump head and write `{tmp_path / 'output' / 'pump.md'}`.")
    assert not seen["view"].startswith("error")
    assert seen["unviewed"] == "inferred" and seen["viewed"] == "confirmed" and "OCR" not in seen["again"]
