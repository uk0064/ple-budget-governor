"""Intake: the project's files listed, copied out and digested in the background, then indexed."""

import asyncio
import contextlib
import os

from ple import kb
from ple.manifest import Deliverable, Manifest
from ple.workers import Workers
from tests import digest_files as files
from tests.container import SandboxContainer


class FakeSession(SandboxContainer):
    def __init__(self, root, instruction="Write the report."):
        super().__init__(root)
        self.workdir = str(root)
        self.instruction = instruction


def project(tmp_path, extra: dict[str, bytes] | None = None):
    root = tmp_path / "work"
    (root / "project").mkdir(parents=True)
    (root / "project" / "spec.pdf").write_bytes(files.vector_pdf(["Voltage drop shall not exceed 3 percent."]))
    (root / "project" / "loads.xlsx").write_bytes(files.xlsx_sheets({"Loads": [["Tag", "kW"], ["P-1", 15]]}))
    for name, data in (extra or {}).items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_bytes(data)
    return root


async def start(session, deliverables=()):
    await kb.intake(session, Manifest(session.workdir, list(deliverables)), Workers())
    return kb.state_for(session)


async def settle(state):
    await asyncio.wait_for(asyncio.shield(state.task), 120)


async def test_intake_digests_and_indexes(tmp_path):
    session = FakeSession(project(tmp_path))
    state = await start(session)
    await settle(state)
    assert state.finished
    assert state.index.search("voltage")[0].rel == "project/spec.pdf"
    assert state.index.search("P-1")[0].rel == "project/loads.xlsx"
    assert kb.status_line(session).startswith("Project index: 2 of 2 files digested")
    await kb.close(session)


async def test_deliverables_not_digested(tmp_path):
    root = project(tmp_path, {"output/report.md": b"draft"})
    session = FakeSession(root)
    state = await start(session, [Deliverable(str(root / "output" / "report.md"), "md", "file")])
    await settle(state)
    assert all("output" not in path for path, _ in state.files)
    await kb.close(session)


async def test_duplicates_digested_once(tmp_path):
    copy = files.vector_pdf(["Voltage drop shall not exceed 3 percent."])
    session = FakeSession(project(tmp_path, {"project/old/spec copy.pdf": copy}))
    state = await start(session)
    await settle(state)
    assert len(state.duplicates) == 1 and len(state.done) == 2
    await kb.close(session)


async def test_intake_returns_while_digest_continues(tmp_path, monkeypatch):
    monkeypatch.setattr(kb, "INTAKE_WAIT_SEC", 0.2)
    monkeypatch.setattr(kb, "DIGEST_TARGET", "tests.worker_targets:slow_digest")
    session = FakeSession(project(tmp_path))
    state = await start(session)
    assert not state.finished
    assert "Indexing continues" in kb.status_line(session)
    await settle(state)
    assert state.finished and len(state.done) == 2
    await kb.close(session)


async def test_storage_budget_stops_digesting(tmp_path, monkeypatch):
    monkeypatch.setattr(kb, "DIGEST_LIMIT", 1)
    session = FakeSession(project(tmp_path))
    state = await start(session)
    await settle(state)
    assert not state.done
    assert set(state.skipped.values()) == {"storage budget"} and len(state.skipped) == 2
    await kb.close(session)


async def test_worker_failure_marks_file_failed(tmp_path, monkeypatch):
    monkeypatch.setattr(kb, "DIGEST_TARGET", "tests.worker_targets:digest_or_die")
    session = FakeSession(project(tmp_path, {"project/bad.pdf": files.vector_pdf(["x"])}))
    state = await start(session)
    await settle(state)
    assert "crashed" in state.failed["project/bad.pdf"]
    assert len(state.done) == 2
    await kb.close(session)


async def test_cancel_stops_digest(tmp_path, monkeypatch):
    monkeypatch.setattr(kb, "INTAKE_WAIT_SEC", 0.1)
    monkeypatch.setattr(kb, "DIGEST_TARGET", "tests.worker_targets:slow_digest")
    session = FakeSession(project(tmp_path))
    state = await start(session)
    root = state.store.root
    await kb.close(session)
    assert state.task.done() and not os.path.exists(root)
    assert kb.state_for(session) is None


async def test_kb_off_no_intake(tmp_path, monkeypatch):
    monkeypatch.setenv("PLE_OFF", "kb,provenance")  # the source check builds the index on its own
    session = FakeSession(project(tmp_path))
    assert await start(session) is None


async def test_pdf_tables_and_ocr_in_second_pass(tmp_path):
    rows = [["Tag", "Load", "Amps"], ["P-1", "Pump", "40"], ["F-2", "Fan", "12"]]
    extra = {"project/schedule.pdf": files.table_pdf(rows), "project/scan.pdf": files.image_only_pdf(["PUMP P-101"])}
    session = FakeSession(project(tmp_path, extra))
    state = await start(session)
    await settle(state)
    assert state.index.table("project/schedule.pdf", "p1t1")[1][0] == "P-1"
    part = state.index.part("project/scan.pdf", "p1")
    assert part["source"] == "ocr" and "P-101" in part["text"]
    infos = {d.rel: d for d in state.index.docs()}
    assert infos["project/scan.pdf"].ocr == 1
    await kb.close(session)


def test_digested_formats_match_the_digest():
    from workstation import digest

    assert set(digest.FORMATS) == kb.DIGESTED


async def test_text_cap_keeps_a_big_file_in_budget(tmp_path, monkeypatch):
    monkeypatch.setattr(kb, "MAX_TEXT_CHARS", 50_000)
    big = "\n".join(f"{n},{n * 3},sensor reading" for n in range(40_000)).encode()
    session = FakeSession(project(tmp_path, {"project/logger.csv": big}))
    state = await start(session)
    await settle(state)
    assert (
        sum(
            len(state.index.part("project/logger.csv", pid)["text"])
            for pid, _, _ in state.index.parts("project/logger.csv")
        )
        <= 50_000
    )
    assert any("not read" in n for n in next(d for d in state.index.docs() if d.rel == "project/logger.csv").notes)
    await kb.close(session)


async def test_searchable_before_the_second_pass(tmp_path, monkeypatch):
    seen = {}

    async def second_pass(state, workers, local, out, rel):
        seen["hits"] = [h.rel for h in state.index.search("voltage")]

    monkeypatch.setattr(kb, "_second_pass", second_pass)
    session = FakeSession(project(tmp_path))
    await settle(await start(session))
    assert seen["hits"] == ["project/spec.pdf"]
    await kb.close(session)


async def test_one_file_error_does_not_stop_the_rest(tmp_path, monkeypatch):
    real = kb.Index.add

    def add(self, rel, digest, refs=()):
        if rel == "project/loads.xlsx":
            raise RuntimeError("disk I/O error")
        return real(self, rel, digest, refs)

    monkeypatch.setattr(kb.Index, "add", add)
    extra = {"project/zz_notes.txt": b"Grounding per the general notes."}
    session = FakeSession(project(tmp_path, extra))
    state = await start(session)
    await settle(state)
    assert "disk I/O error" in state.failed["project/loads.xlsx"]
    assert "project/zz_notes.txt" in state.done
    await kb.close(session)


async def test_cancelled_intake_closes_the_index(tmp_path, monkeypatch):
    monkeypatch.setattr(kb, "DIGEST_TARGET", "tests.worker_targets:slow_digest")
    session = FakeSession(project(tmp_path))
    task = asyncio.create_task(kb.intake(session, Manifest(session.workdir, []), Workers()))
    while kb.state_for(session) is None:
        await asyncio.sleep(0.02)
    state = kb.state_for(session)
    await asyncio.sleep(0.2)
    task.cancel()
    with contextlib.suppress(asyncio.CancelledError):
        await task
    assert kb.state_for(session) is None and state.task.done() and not os.path.exists(state.store.root)
