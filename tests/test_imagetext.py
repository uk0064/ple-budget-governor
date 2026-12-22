"""read_file on an image: its OCR text with `imagetext` on, the sample's binary notice with it off."""

from ple import kb
from tests.digest_files import text_png
from tests.sse import chat_sse
from tests.test_e2e_guard import run_scripted
from tests.test_e2e_states import last_tool

TASK = "Read the drawing in the work folder and say what it shows."


def read(path):
    return chat_sse(tool_call=("read_file", {"path": str(path)}))


async def run(tmp_path, data, env=None):
    image = tmp_path / "work" / "sheet.png"
    image.parent.mkdir(parents=True, exist_ok=True)
    image.write_bytes(data)
    turns = [read(image), chat_sse(text="done")]
    result, model, _ = await run_scripted(tmp_path, turns, TASK, env=env)
    return last_tool(model.requests[1]), "\n".join(result.logs)


async def test_read_file_on_an_image_returns_its_text(tmp_path):
    png, _ = text_png("PANEL QX-417")
    result, log = await run(tmp_path, png)
    assert "[OCR, inferred] " in result and "text read from the image by OCR" in result
    assert "QX-417" in result
    assert "ple: imagetext: " in log


async def test_read_file_on_an_image_with_imagetext_off_is_the_sample_notice(tmp_path):
    png, _ = text_png("PANEL QX-417")
    result, _ = await run(tmp_path, png, env={"PLE_OFF": "imagetext"})
    assert "is a binary file" in result and "QX-417" not in result


async def test_a_failed_ocr_falls_back_to_the_sample_notice(tmp_path):
    result, log = await run(tmp_path, b"\x89PNG\r\n\x1a\n\0\0not an image at all")
    assert "is a binary file" in result
    assert "failed" in log


def test_the_page_view_lets_a_picture_count_when_no_text_holds_the_value(monkeypatch):
    monkeypatch.setenv("PLE_OFF", "")
    on = kb.view_description()
    monkeypatch.setenv("PLE_OFF", "imagetext")
    off = kb.view_description()
    assert on != off
    assert "never from the picture alone" in off
    assert "inferred" in on


def offered_read_file(model) -> str:
    """The read_file description in the first request's tool list."""
    tools = model.requests[0]["tools"]
    return next(t["function"]["description"] for t in tools if t["function"]["name"] == "read_file")


async def test_the_read_file_description_says_an_image_answers_with_its_text(tmp_path):
    _, model, _ = await run_scripted(tmp_path, [chat_sse(text="done")], TASK)
    description = offered_read_file(model)
    assert "image" in description and "OCR" in description


async def test_with_imagetext_off_read_file_keeps_the_sample_description(tmp_path):
    _, model, _ = await run_scripted(tmp_path, [chat_sse(text="done")], TASK, env={"PLE_OFF": "imagetext"})
    assert offered_read_file(model) == "Read a text file from the task container."
