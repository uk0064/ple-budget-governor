"""File operations on the task container: atomic writes, path probes and temp-file sweeps.

Everything goes through three Session methods (exec, read_file, write_file), so the same code runs against
the real evaluator and against a local folder in tests.
"""

import asyncio
import contextlib
import posixpath
import re
import secrets
import shlex
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import PurePosixPath
from typing import Protocol

TEMP_MARK = ".ple-tmp-"
COMMAND_TIMEOUT_SEC = 30
LISTING_DEPTH = 3
LISTING_MAX = 2000
READ_LIMIT = 10_000_000  # the most one read_file returns
PAGE_BYTES = 90_000  # each listing page stays under the evaluator's 100 KB exec output cap
MAX_PAGES = 40
_PAGE_RE = re.compile(r"^#page (\d+) (\d+)$")


class Container(Protocol):
    async def exec(self, command: str, timeout_sec: int = 120) -> dict: ...

    async def read_file(self, path: str) -> bytes: ...

    async def write_file(self, path: str, data: bytes | str, append: bool = False) -> int: ...


class ContainerError(RuntimeError):
    """A container command failed; the message carries its output."""


@dataclass(frozen=True)
class PathInfo:
    kind: str  # "file", "dir", "link", "missing" or "other"
    size: int = 0
    mtime: int = 0


def temp_path(path: str) -> str:
    """The temporary sibling an atomic write of `path` uses: hidden, marked, and in the same folder."""
    p = PurePosixPath(path)
    return str(p.parent / f".{p.name}{TEMP_MARK}{secrets.token_hex(4)}")


async def _run(c: Container, script: str) -> dict:
    """Runs one shell script; the container's exec already runs it with `bash -c`."""
    return await c.exec(script, COMMAND_TIMEOUT_SEC)


async def probe(c: Container, path: str) -> PathInfo:
    """What is at `path`: a regular file (with size and mtime), a directory, a symlink, something else, or nothing."""
    q = shlex.quote(path)
    script = (
        f"if [ -L {q} ]; then echo link; "
        f"elif [ -f {q} ]; then echo file $(stat -c '%s %Y' -- {q} 2>/dev/null || stat -f '%z %m' -- {q}); "
        f"elif [ -d {q} ]; then echo dir; "
        f"elif [ -e {q} ]; then echo other; "
        "else echo missing; fi"
    )
    result = await _run(c, script)
    words = (result.get("output") or "").split()
    if not words:
        raise ContainerError(f"probe {path}: no answer (exit {result.get('exit_code')})")
    if words[0] == "file" and len(words) >= 3:
        return PathInfo("file", int(words[1]), int(words[2]))
    return PathInfo(words[0])


SUM_MAX_BYTES = 10_000_000  # larger files are told apart by size and time alone


async def checksum(c: Container, path: str) -> str:
    """The CRC `cksum` gives a regular file of at most SUM_MAX_BYTES (the same on GNU and BSD), or "" for a
    larger file, anything else, or a failed read."""
    q = shlex.quote(path)
    script = f"[ -f {q} ] && [ ! -L {q} ] && [ $(wc -c < {q}) -le {SUM_MAX_BYTES} ] && cksum < {q}"
    words = ((await _run(c, script)).get("output") or "").split()
    return words[0] if words and words[0].isdigit() else ""


async def files_in(c: Container, folder: str) -> frozenset[str]:
    """The regular files of more than 0 bytes under `folder`, each as "size mtime path"; empty when there is no
    such folder. Temp files of atomic writes are left out."""
    q = shlex.quote(folder)
    where = f"find {q} -maxdepth {LISTING_DEPTH} -type f -size +0c ! -name {shlex.quote('*' + TEMP_MARK + '*')}"
    script = (
        f"[ -d {q} ] || exit 0; "
        "if stat -c %s / >/dev/null 2>&1; "
        f"then {where} -exec stat -c '%s %Y %n' -- {{}} +; "
        f"else {where} -exec stat -f '%z %m %N' -- {{}} +; "
        f"fi 2>/dev/null | head -n {LISTING_MAX}"
    )
    result = await _run(c, script)
    return frozenset(line.strip() for line in (result.get("output") or "").splitlines() if line.strip())


async def atomic_write(c: Container, path: str, data: bytes) -> int:
    """Writes `data` to a temporary sibling of `path`, then moves it into place. Returns the bytes written.

    A directory at `path` is refused and left untouched; a symlink at `path` is replaced by a regular file.
    """
    folder = str(PurePosixPath(path).parent)
    tmp = temp_path(path)
    qdir, qtmp, qpath = shlex.quote(folder), shlex.quote(tmp), shlex.quote(path)
    made = await _run(c, f"mkdir -p -- {qdir}")
    if made.get("exit_code") != 0:
        raise ContainerError(f"cannot create {folder}: {(made.get('output') or '').strip()}")
    try:
        await c.write_file(tmp, data)
    except BaseException:
        with contextlib.suppress(Exception):  # best effort: the original error matters more
            await _run(c, f"rm -f -- {qtmp}")
        raise
    script = (
        f"if [ -d {qpath} ] && [ ! -L {qpath} ]; then rm -f -- {qtmp}; echo {shlex.quote(path + ' is a directory')}; exit 3; fi; "
        f"mv -f -- {qtmp} {qpath}"
    )
    moved = await _run(c, script)
    if moved.get("exit_code") != 0:
        await _run(c, f"rm -f -- {qtmp}")
        raise ContainerError((moved.get("output") or "").strip() or f"cannot move into {path}")
    return len(data)


async def sweep_temps(c: Container, directories: Iterable[str]) -> int:
    """Deletes atomic-write temp files left directly in `directories`. Returns how many were removed."""
    dirs = sorted(set(directories))
    if not dirs:
        return 0
    quoted = " ".join(shlex.quote(d) for d in dirs)
    pattern = shlex.quote(f"*{TEMP_MARK}*")
    script = (
        f'for d in {quoted}; do [ -d "$d" ] && find "$d" -maxdepth 1 -type f -name {pattern} -print -delete; done; true'
    )
    result = await _run(c, script)
    return len([line for line in (result.get("output") or "").splitlines() if line.strip()])


async def list_tree(
    c: Container, root: str, exclude: Iterable[str], max_files: int = 5000
) -> tuple[list[tuple[str, int]], int]:
    """The regular files under `root` with their sizes in bytes, and how many files there are in all.

    Hidden names, caches, temp files of atomic writes and the `exclude` paths are skipped. The listing is read in
    pages so that no page passes the exec output cap; a root that cannot be listed gives nothing.
    """
    root = posixpath.normpath(root)
    prune = ["-name '.*'", "-name __pycache__", "-name node_modules"]
    for path in exclude:
        rel = posixpath.relpath(posixpath.normpath(path), root)
        if not rel.startswith("..") and rel != ".":
            prune.append(f"-path {shlex.quote('./' + rel)}")
    where = (
        f"find . -mindepth 1 \\( {' -o '.join(prune)} \\) -prune -o -type f "
        f"! -name {shlex.quote('*' + TEMP_MARK + '*')}"
    )
    listing = (
        f"cd -- {shlex.quote(root)} 2>/dev/null || exit 3; "
        f"if stat -c %s / >/dev/null 2>&1; then {where} -exec stat -c '%s %n' -- {{}} +; "
        f"else {where} -exec stat -f '%z %N' -- {{}} +; fi 2>/dev/null"
    )
    files: list[tuple[str, int]] = []
    start, total = 0, 0
    for _ in range(MAX_PAGES):
        page = (
            f"{{ {listing}; }} | awk -v a={start} -v m={max_files} -v cap={PAGE_BYTES} "
            "'NR>a && NR<=m && !stop { if (n + length($0) + 1 > cap) stop = 1; "
            'else { print; n += length($0) + 1; last = NR } } END { print "#page " (last ? last : a) " " NR }\''
        )
        result = await c.exec(page, COMMAND_TIMEOUT_SEC)
        lines = (result.get("output") or "").splitlines()
        marker = _PAGE_RE.match(lines[-1]) if lines else None
        if not marker:
            break
        last, total = int(marker.group(1)), int(marker.group(2))
        for line in lines[:-1]:
            size, _, rel = line.partition(" ")
            if size.isdigit() and rel.startswith("./"):
                files.append((posixpath.join(root, rel[2:]), int(size)))
        if last <= start or last >= min(total, max_files):
            break
        start = last
    return files, total


def _write_local(dest: str, data: bytes, append: bool) -> None:
    with open(dest, "ab" if append else "wb") as f:
        f.write(data)


async def pull(
    c: Container, path: str, size: int, dest: str, *, part_bytes: int = 8_000_000, temp_dir: str = "/tmp"
) -> None:
    """Copies the container file `path` (`size` bytes) to the local path `dest`.

    A file over the read limit is cut into parts in the container's `temp_dir`, and each part is read and deleted.
    Raises ContainerError when the bytes copied differ from `size`.
    """
    if size <= READ_LIMIT:
        data = await c.read_file(path)
        if len(data) != size:
            raise ContainerError(f"{path}: read {len(data)} bytes, size was {size}")
        await asyncio.to_thread(_write_local, dest, data, False)
        return
    part = posixpath.join(temp_dir, f"{TEMP_MARK}part-{secrets.token_hex(6)}")
    qpath, qpart = shlex.quote(path), shlex.quote(part)
    copied = 0
    try:
        await asyncio.to_thread(_write_local, dest, b"", False)
        while copied < size:
            cut = await _run(c, f"tail -c +{copied + 1} -- {qpath} | head -c {part_bytes} > {qpart}")
            if cut.get("exit_code") != 0:
                raise ContainerError(f"cannot cut {path}: {(cut.get('output') or '').strip()}")
            data = await c.read_file(part)
            if not data:
                break
            await asyncio.to_thread(_write_local, dest, data, True)
            copied += len(data)
    finally:
        with contextlib.suppress(Exception):  # best effort: the copy's own error matters more
            await _run(c, f"rm -f -- {qpart}")
    if copied != size:
        raise ContainerError(f"{path}: copied {copied} bytes, size was {size}")
