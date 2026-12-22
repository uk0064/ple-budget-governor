import os

import pytest

from ple.container import TEMP_MARK, ContainerError, atomic_write, files_in, list_tree, probe, pull, sweep_temps
from tests.container import SandboxContainer


def temps(folder):
    return [f for f in folder.iterdir() if TEMP_MARK in f.name]


async def test_atomic_write_creates_parents_and_leaves_no_temp(tmp_path):
    c = SandboxContainer(tmp_path)
    p = tmp_path / "out" / "deep" / "a.json"
    assert await atomic_write(c, str(p), b'{"a": 1}') == 8
    assert p.read_bytes() == b'{"a": 1}'
    assert not temps(p.parent)


async def test_atomic_write_quotes_awkward_paths(tmp_path):
    c = SandboxContainer(tmp_path)
    p = tmp_path / "out dir" / "it's $HOME `x`.md"
    await atomic_write(c, str(p), b"hi")
    assert p.read_bytes() == b"hi"
    assert not temps(p.parent)


async def test_atomic_write_refuses_directory(tmp_path):
    c = SandboxContainer(tmp_path)
    d = tmp_path / "out" / "report.md"
    d.mkdir(parents=True)
    with pytest.raises(ContainerError, match="directory"):
        await atomic_write(c, str(d), b"x")
    assert list(d.iterdir()) == []
    assert not temps(d.parent)


async def test_atomic_write_replaces_symlink_with_file(tmp_path):
    c = SandboxContainer(tmp_path)
    target = tmp_path / "input.md"
    target.write_bytes(b"input")
    link = tmp_path / "out.md"
    link.symlink_to(target)
    await atomic_write(c, str(link), b"new")
    assert not link.is_symlink()
    assert link.read_bytes() == b"new"
    assert target.read_bytes() == b"input"


async def test_probe_kinds(tmp_path):
    c = SandboxContainer(tmp_path)
    f = tmp_path / "a.csv"
    f.write_bytes(b"abc")
    (tmp_path / "d").mkdir()
    (tmp_path / "l").symlink_to(f)
    info = await probe(c, str(f))
    assert info.kind == "file"
    assert info.size == 3
    assert info.mtime > 0
    kinds = [(await probe(c, str(tmp_path / n))).kind for n in ("d", "l", "nope")]
    assert kinds == ["dir", "link", "missing"]


async def test_sweep_temps_removes_only_marked_files(tmp_path):
    c = SandboxContainer(tmp_path)
    out = tmp_path / "output"
    out.mkdir()
    (out / f".a.md{TEMP_MARK}1234").write_text("x")
    (out / "a.md").write_text("keep")
    assert await sweep_temps(c, [str(out), str(tmp_path / "absent")]) == 1
    assert [f.name for f in out.iterdir()] == ["a.md"]


async def test_files_in_lists_non_empty_files_and_skips_temp_files(tmp_path):
    c = SandboxContainer(tmp_path)
    folder = tmp_path / "pack"
    (folder / "sub").mkdir(parents=True)
    (folder / "a.csv").write_bytes(b"abc")
    (folder / "sub" / "b c.txt").write_bytes(b"12345")
    (folder / "empty.txt").write_bytes(b"")
    (folder / f".a.csv{TEMP_MARK}1234").write_bytes(b"x")
    held = await files_in(c, str(folder))
    assert sorted(line.split(" ", 2)[2] for line in held) == [f"{folder}/a.csv", f"{folder}/sub/b c.txt"]
    assert sorted(line.split(" ", 2)[0] for line in held) == ["3", "5"]
    assert await files_in(c, str(tmp_path / "nope")) == frozenset()


async def test_list_tree_sizes_and_excludes(tmp_path):
    c = SandboxContainer(tmp_path)
    (tmp_path / "project" / "a").mkdir(parents=True)
    (tmp_path / "project" / "a" / "one.pdf").write_bytes(b"x" * 5)
    (tmp_path / "project" / "two.csv").write_bytes(b"y" * 12)
    (tmp_path / "project" / ".hidden").write_bytes(b"z")
    (tmp_path / "project" / "output").mkdir()
    (tmp_path / "project" / "output" / "report.md").write_bytes(b"r")
    root = str(tmp_path / "project")
    files, total = await list_tree(c, root, [str(tmp_path / "project" / "output")])
    assert sorted(files) == [(f"{root}/a/one.pdf", 5), (f"{root}/two.csv", 12)]
    assert total == 2


async def test_list_tree_caps_and_counts(tmp_path):
    c = SandboxContainer(tmp_path)
    for n in range(5):
        (tmp_path / f"f{n}.txt").write_bytes(b"a" * (n + 1))
    files, total = await list_tree(c, str(tmp_path), [], max_files=2)
    assert len(files) == 2 and total == 5


async def test_list_tree_missing_root(tmp_path):
    c = SandboxContainer(tmp_path)
    assert await list_tree(c, str(tmp_path / "nope"), []) == ([], 0)


async def test_pull_small_file(tmp_path):
    c = SandboxContainer(tmp_path)
    src = tmp_path / "small.bin"
    src.write_bytes(b"abc" * 100)
    dest = tmp_path / "local" / "small.bin"
    dest.parent.mkdir()
    await pull(c, str(src), 300, str(dest))
    assert dest.read_bytes() == b"abc" * 100


async def test_pull_over_read_limit(tmp_path):
    c = SandboxContainer(tmp_path)
    data = os.urandom(23_000_001)
    src = tmp_path / "big.pdf"
    src.write_bytes(data)
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    dest = tmp_path / "big.local"
    await pull(c, str(src), len(data), str(dest), part_bytes=8_000_000, temp_dir=str(scratch))
    assert dest.read_bytes() == data
    assert not [f for f in scratch.iterdir() if TEMP_MARK in f.name]


async def test_pull_size_mismatch_raises(tmp_path):
    c = SandboxContainer(tmp_path)
    src = tmp_path / "a.txt"
    src.write_bytes(b"12345")
    with pytest.raises(ContainerError, match="size"):
        await pull(c, str(src), 9, str(tmp_path / "a.local"))


async def test_odd_names_list_and_pull(tmp_path):
    c = SandboxContainer(tmp_path)
    names = ["a b.pdf", "it's.xlsx", "-dash.txt", "Größe.csv"]
    for n, name in enumerate(names):
        (tmp_path / name).write_bytes(bytes([65 + n]) * (n + 1))
    files, total = await list_tree(c, str(tmp_path), [])
    assert total == 4
    assert sorted(os.path.basename(p) for p, _ in files) == sorted(names)
    for path, size in files:
        dest = tmp_path / "pulled"
        await pull(c, path, size, str(dest))
        assert dest.read_bytes() == (tmp_path / os.path.basename(path)).read_bytes()
