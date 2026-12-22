"""The intake probe: what the task container offers and which files the task shipped."""

from pathlib import Path

from ple import probe
from ple.container import TEMP_MARK
from tests.container import SandboxContainer


async def test_the_probe_lists_files_with_sizes(tmp_path):
    (tmp_path / "specs").mkdir()
    (tmp_path / "specs" / "a.txt").write_bytes(b"12345")
    (tmp_path / "specs" / "b.txt").write_bytes(b"x" * 2048)
    p = await probe.run(SandboxContainer(tmp_path), str(tmp_path))
    assert p.files == (("specs/a.txt", 5), ("specs/b.txt", 2048))
    assert p.more_files == 0


async def test_the_probe_reports_python_and_modules(tmp_path):
    p = await probe.run(SandboxContainer(tmp_path), str(tmp_path))
    assert p.python.startswith("3.")
    assert set(p.modules) <= set(probe.MODULES)
    assert set(p.tools) <= set(probe.TOOLS)
    assert "zip" in p.tools or "git" in p.tools


async def test_more_files_than_the_limit_are_counted(tmp_path):
    for n in range(130):
        (tmp_path / f"f{n:03}.txt").write_bytes(b"x")
    p = await probe.run(SandboxContainer(tmp_path), str(tmp_path))
    assert len(p.files) == probe.MAX_FILES == 120
    assert p.files[0] == ("f000.txt", 1)
    assert p.more_files == 10


async def test_hidden_cache_and_temp_files_are_left_out_and_deep_folders_are_not_entered(tmp_path):
    deep = tmp_path / "a" / "b" / "c" / "d" / "e" / "f"
    (deep / "g").mkdir(parents=True)
    (deep / "kept.txt").write_bytes(b"1")
    (deep / "g" / "too_deep.txt").write_bytes(b"1")
    (tmp_path / ".git").mkdir()
    (tmp_path / ".git" / "config").write_bytes(b"1")
    (tmp_path / "__pycache__").mkdir()
    (tmp_path / "__pycache__" / "m.pyc").write_bytes(b"1")
    (tmp_path / f"out.csv{TEMP_MARK}ab12").write_bytes(b"1")
    (tmp_path / "link.txt").symlink_to(deep / "kept.txt")
    p = await probe.run(SandboxContainer(tmp_path), str(tmp_path))
    assert p.files == (("a/b/c/d/e/f/kept.txt", 1),)


async def test_a_container_without_python_gives_no_probe(tmp_path):
    class NoPython(SandboxContainer):
        async def exec(self, command, timeout_sec=120):
            return {"exit_code": 127, "output": ""}

    assert await probe.run(NoPython(tmp_path), str(tmp_path)) is None


class Odd(SandboxContainer):
    """A container whose answer to any command is `output`."""

    def __init__(self, root, output):
        super().__init__(root)
        self.output = output

    async def exec(self, command, timeout_sec=120):
        return {"exit_code": 0, "output": self.output}


async def test_a_file_name_the_container_could_not_decode_is_safe_to_send(tmp_path):
    answer = '{"python": "3.11.4", "modules": [], "tools": [], "files": [["caf\\udce9/plan.txt", 5]], "more": 0}'
    p = await probe.run(Odd(tmp_path, answer), str(tmp_path))
    assert p.files == (("caf?/plan.txt", 5),)
    assert "caf?/plan.txt (5 B)" in probe.note(p).encode("utf-8").decode("utf-8")


async def test_an_answer_that_is_not_the_probe_gives_no_probe(tmp_path):
    for output in ("Traceback (most recent call last):", '["a list"]', '{"python": 3, "files": "x"}'):
        assert await probe.run(Odd(tmp_path, output), str(tmp_path)) is None


async def test_a_failing_container_gives_no_probe(tmp_path):
    class Broken(SandboxContainer):
        async def exec(self, command, timeout_sec=120):
            raise RuntimeError("container went away")

    assert await probe.run(Broken(tmp_path), str(tmp_path)) is None


async def test_the_root_folder_is_not_walked(tmp_path):
    class Counting(SandboxContainer):
        calls = 0

        async def exec(self, command, timeout_sec=120):
            Counting.calls += 1
            return await super().exec(command, timeout_sec)

    assert await probe.run(Counting(tmp_path), "/") is None
    assert Counting.calls == 0


async def test_probe_off_asks_nothing(tmp_path, monkeypatch):
    monkeypatch.setenv("PLE_OFF", "probe")
    assert await probe.run(SandboxContainer(tmp_path), str(tmp_path)) is None


def test_the_note_lists_what_the_container_has():
    p = probe.Probe("3.12.3", ("numpy", "openpyxl"), ("zip",), (("specs/a.txt", 812), ("b.pdf", 34_400)), 3)
    missing = ", ".join(m for m in probe.MODULES if m not in ("numpy", "openpyxl"))
    assert probe.note(p) == (
        "\n\nThe container\n"
        f"Python 3.12.3. Importable: numpy, openpyxl. Not installed: {missing}. Command-line tools: zip.\n"
        "Files (5):\n"
        "- specs/a.txt (812 B)\n"
        "- b.pdf (34 kB)\n"
        "- and 3 more"
    )


def test_a_line_with_nothing_to_list_reads_none():
    note = probe.note(probe.Probe("3.11.2", (), (), (), 0))
    assert "Importable: none. " in note
    assert "Command-line tools: none.\n" in note
    assert note.endswith("Files (0): none")


def test_sizes_read_in_bytes_kilobytes_and_megabytes():
    assert [probe.size(n) for n in (0, 812, 34_400, 2_100_000, 3_200_000_000)] == [
        "0 B",
        "812 B",
        "34 kB",
        "2.1 MB",
        "3.2 GB",
    ]


def test_the_note_stays_short():
    files = tuple((f"{'d' * 70}/{n:05}.txt", 1_000) for n in range(120))
    note = probe.note(probe.Probe("3.12.3", (), (), files, 4))
    assert len(note) <= probe.MAX_NOTE_CHARS == 5_000
    listed = note.count("\n- ") - 1
    assert 0 < listed < 120
    assert note.endswith(f"- and {124 - listed} more")
    assert "Files (124):" in note


def test_no_probe_no_note():
    assert probe.note(None) == ""


async def test_probe_reports_the_os(tmp_path):
    import platform

    p = await probe.run(SandboxContainer(tmp_path), str(tmp_path))
    try:
        lines = Path(probe.OS_RELEASE).read_text().splitlines()
    except OSError:
        lines = []
    named = [line.split("=", 1)[1].strip().strip("\"'") for line in lines if line.startswith("PRETTY_NAME=")]
    # the distribution names itself where it can (Linux); otherwise the kernel's name and release (macOS)
    if named and named[0]:
        assert p.os == named[0]
    else:
        assert p.os.startswith(platform.system())
    assert f"OS: {p.os}." in probe.note(p)


async def test_probe_without_python_lists_tools_and_files(tmp_path):
    class NoPython(SandboxContainer):
        async def exec(self, command, timeout_sec=120):
            return await super().exec(command.replace("command -v python3", "false"), timeout_sec)

    (tmp_path / "specs").mkdir()
    (tmp_path / "specs" / "a b.txt").write_bytes(b"12345")
    (tmp_path / ".git").mkdir()
    (tmp_path / ".git" / "config").write_bytes(b"1")
    (tmp_path / f"out.csv{TEMP_MARK}ab12").write_bytes(b"1")
    deep = tmp_path / "a" / "b" / "c" / "d" / "e" / "f"
    (deep / "g").mkdir(parents=True)
    (deep / "kept.txt").write_bytes(b"1")
    (deep / "g" / "too_deep.txt").write_bytes(b"1")
    p = await probe.run(NoPython(tmp_path), str(tmp_path))
    assert (p.python, p.modules) == ("", ())
    assert p.files == (("a/b/c/d/e/f/kept.txt", 1), ("specs/a b.txt", 5))
    assert "zip" in p.tools or "git" in p.tools
    assert p.os and "No Python 3" in probe.note(p)


async def test_the_os_line_and_the_shell_probe_follow_their_switch(tmp_path, monkeypatch):
    class NoPython(SandboxContainer):
        async def exec(self, command, timeout_sec=120):
            command = command.replace("command -v python3", "false").replace("python3 -c", "false")
            return await super().exec(command, timeout_sec)

    monkeypatch.setenv("PLE_OFF", "probeos")
    p = await probe.run(SandboxContainer(tmp_path), str(tmp_path))
    assert p.os == "" and "OS: " not in probe.note(p)
    assert await probe.run(NoPython(tmp_path), str(tmp_path)) is None


class ShellOnly(SandboxContainer):
    """A container without Python 3; keeps what the shell probe printed."""

    printed = ""

    async def exec(self, command, timeout_sec=120):
        command = command.replace("command -v python3", "false")
        result = await super().exec(command, timeout_sec)
        ShellOnly.printed = str(result.get("output") or "")
        return result


async def test_the_shell_probe_sorts_and_counts_in_the_shell(tmp_path):
    for n in range(probe.MAX_FILES + 10):
        (tmp_path / f"sheet-{n:03d}.txt").write_bytes(b"1")
    p = await probe.run(ShellOnly(tmp_path), str(tmp_path))
    assert len(p.files) == probe.MAX_FILES and p.more_files == 10
    assert p.files[0][0] == "sheet-000.txt" and p.files[-1][0] == f"sheet-{probe.MAX_FILES - 1:03d}.txt"
    assert sum(line.startswith("file\t") for line in ShellOnly.printed.splitlines()) == probe.MAX_FILES


async def test_the_os_line_reads_os_release_first(tmp_path, monkeypatch):
    release = tmp_path / "os-release"
    release.write_text('NAME="Debian GNU/Linux"\nPRETTY_NAME="Debian GNU/Linux 12 (bookworm)"\nID=debian\n')
    monkeypatch.setattr(probe, "OS_RELEASE", str(release))
    work = tmp_path / "work"
    work.mkdir()
    assert (await probe.run(SandboxContainer(work), str(work))).os == "Debian GNU/Linux 12 (bookworm)"
    assert (await probe.run(ShellOnly(work), str(work))).os == "Debian GNU/Linux 12 (bookworm)"
