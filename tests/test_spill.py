"""Long tool outputs: saved whole in the task container, with the model told where."""

import pytest

import serve
from ple import spill
from tests.container import SandboxContainer

LIMIT = 3_000


class Session(SandboxContainer):
    pass


class Broken(SandboxContainer):
    async def write_file(self, path, data, append=False):
        raise OSError("disk full")


@pytest.fixture
def out_dir(tmp_path, monkeypatch):
    folder = tmp_path / "outputs"
    monkeypatch.setattr(spill, "OUT_DIR", str(folder))
    return folder


def long_text() -> str:
    return "".join(f"line {n}: " + "x" * 40 + "\n" for n in range(500))


async def test_short_text_unchanged(tmp_path, out_dir):
    session = Session(tmp_path)
    assert await spill.keep_long(session, "bash", "short", LIMIT) == "short"
    assert not out_dir.exists()


async def test_long_text_saved_and_pointed(tmp_path, out_dir):
    session = Session(tmp_path)
    text = long_text()
    answer = await spill.keep_long(session, "bash", text, LIMIT)
    saved = out_dir / "1-bash.txt"
    assert saved.read_text() == text
    assert answer.startswith(text[: LIMIT * 2 // 3])
    assert answer.endswith(text[-500:])
    assert f"{len(text)} characters, 500 lines in all" in answer and str(saved) in answer
    assert len(answer) <= LIMIT
    again = await spill.keep_long(session, "mcp:odd/name", text, LIMIT)
    assert (out_dir / "2-mcp_odd_name.txt").exists() and "2-mcp_odd_name.txt" in again


async def test_write_failure_falls_back_to_clip(tmp_path, out_dir):
    text = long_text()
    assert await spill.keep_long(Broken(tmp_path), "bash", text, LIMIT) == serve.clip(text, LIMIT)


async def test_spill_off_is_clip(tmp_path, out_dir, monkeypatch):
    monkeypatch.setenv("PLE_OFF", "spill")
    text = long_text()
    assert await spill.keep_long(Session(tmp_path), "bash", text, LIMIT) == serve.clip(text, LIMIT)
    assert not out_dir.exists()


async def test_a_long_read_points_at_the_file_itself(tmp_path, out_dir):
    text = long_text()
    for path in (f"{out_dir}/1-bash.txt", "/work/specs/notes.txt"):
        answer = await spill.keep_long(Session(tmp_path), "read_file", text, LIMIT, {"path": path})
        assert f"the whole file is {path}" in answer and "sed -n" in answer and len(answer) <= LIMIT
    assert not out_dir.exists()


async def test_the_pointer_names_shell_tools(tmp_path, out_dir):
    answer = await spill.keep_long(Session(tmp_path), "bash", long_text(), LIMIT)
    assert "sed -n" in answer and "grep" in answer and "read_file" not in answer


def test_clip_matches_the_sample():
    for text in ("", "abc", long_text()):
        for limit in (10, 600, LIMIT, 100_000):
            assert spill.clip(text, limit) == serve.clip(text, limit)


async def test_outputs_saved_at_the_same_time_keep_their_own_files(tmp_path, out_dir):
    import asyncio

    session = Session(tmp_path)
    texts = [long_text().replace("x", str(n)) for n in range(3)]
    replies = await asyncio.gather(*(spill.keep_long(session, "bash", t, 1000) for t in texts))
    paths = {r.split("the whole output is in ")[1].split()[0].rstrip(".]") for r in replies}
    assert len(paths) == 3
