"""The project index inside the sample harness, run as a subprocess against a scripted model."""

from tests import digest_files as files
from tests.sse import chat_sse
from tests.test_e2e_guard import run_scripted, write

KB = ["kb_search", "kb_read", "kb_table", "kb_refs", "kb_view_page", "kb_count"]


def project(tmp_path):
    root = tmp_path / "work"
    (root / "project").mkdir(parents=True)
    pages = ["General notes on submittals.", "Voltage drop shall not exceed 3 percent."]
    (root / "project" / "spec.pdf").write_bytes(files.vector_pdf(pages))
    return root


def tool_names(request):
    return [t["function"]["name"] for t in request.get("tools", [])]


async def test_search_then_view_sends_the_page_image(tmp_path):
    root = project(tmp_path)
    turns = [
        chat_sse(tool_call=("kb_search", {"query": "voltage drop"})),
        chat_sse(tool_call=("kb_view_page", {"path": "project/spec.pdf", "page": 2})),
        write(root / "out" / "memo.md", "Voltage drop is limited to 3 percent (spec.pdf page 2).\n"),
        chat_sse(text="done"),
    ]
    instruction = f"Write `{root}/out/memo.md`."
    _, model, log = await run_scripted(tmp_path, turns, instruction, env={"MODEL_NAME": "gemini-3.8-flash"})
    first = model.requests[0]
    assert all(name in tool_names(first) for name in KB)
    assert "kb_search and kb_read" in first["messages"][0]["content"]
    assert "Project index: 1 of 1 files digested" in first["messages"][1]["content"]
    search = model.requests[1]["messages"][-1]
    assert search["role"] == "tool" and search["content"].startswith("project/spec.pdf p2 [vector]")
    messages = model.requests[2]["messages"]
    view, image = messages[-2], messages[-1]
    assert view["role"] == "tool" and "page 2 of 2" in view["content"] and "minutes left]" in view["content"]
    assert image["role"] == "user" and isinstance(image["content"], list)
    url = image["content"][1]["image_url"]["url"]
    assert url.startswith("data:image/jpeg;base64,")
    assert "TypeError" not in log and "Traceback" not in log


async def test_kb_off_offers_no_kb_tools(tmp_path):
    root = project(tmp_path)
    instruction = f"Write `{root}/out/memo.md`."
    _, model, _ = await run_scripted(tmp_path, [chat_sse(text="done")], instruction, env={"PLE_OFF": "kb"})
    first = model.requests[0]
    assert not set(KB) & set(tool_names(first))
    assert "Project index" not in first["messages"][0]["content"] + first["messages"][1]["content"]


async def test_superseded_by_transmittal_reaches_the_model_and_the_citation_check(tmp_path):
    root = tmp_path / "work"
    (root / "dwg").mkdir(parents=True)
    (root / "admin").mkdir()
    (root / "dwg" / "E-210_Lighting.pdf").write_bytes(
        files.vector_pdf(["SHEET E-210 REV C 2030-04-01\nHall 4: 300 lx."])
    )
    (root / "dwg" / "E-210_Lighting_Plan.pdf").write_bytes(
        files.vector_pdf(["SHEET E-210 REV D 2030-11-02\nHall 4: 350 lx."])
    )
    sent = (
        "Document Transmittal TR-031\nitem document revision date status\n7 E-210 Lighting Plan C 2030-04-01 superseded"
    )
    (root / "admin" / "TR-031_Transmittal.pdf").write_bytes(files.vector_pdf([sent]))
    target = root / "out" / "register.csv"
    turns = [
        chat_sse(tool_call=("kb_search", {"query": "hall 4 lux"})),
        write(target, "id,requirement,value,source\nR1,hall 4 lighting,300 lx,E-210 Rev C note 4\n"),
        chat_sse(text="done"),
        chat_sse(text="done again"),
        chat_sse(text="done at last"),
    ]
    instruction = f"Write `{target}` with columns `id`, `requirement`, `value` and `source`."
    _, model, log = await run_scripted(tmp_path, turns, instruction, env={"MODEL_NAME": "gemini-3.8-flash"})
    listed = "admin/TR-031_Transmittal.pdf lists E-210 rev C as superseded"
    first = model.requests[0]["messages"][1]["content"]
    assert f"- dwg/E-210_Lighting.pdf: not current ({listed}" in first
    search = model.requests[1]["messages"][-1]["content"]
    assert f"dwg/E-210_Lighting.pdf [not current: {listed}]" in search
    notes = [m["content"] for r in model.requests for m in r["messages"] if m["role"] == "user"]
    assert any(f"{target} cites dwg/E-210_Lighting.pdf, which looks superseded ({listed}" in n for n in notes)
    assert "Traceback" not in log
