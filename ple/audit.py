"""The deliverable audit: checks every graded path on disk before the trial ends.

Each path is present, a regular file, non-empty and parses; a zip holds the files the instruction lists and is
not older than the loose files it packages. The whole audit is time-boxed; paths it doesn't reach are reported
as unchecked.
"""

import asyncio
import contextlib
import posixpath
import re
import shlex
from dataclasses import dataclass

from ple.container import TEMP_MARK, Container, probe
from ple.manifest import Deliverable, Manifest
from ple.readback import Content
from ple.roundtrip import Parsed, check_issued, format_of
from ple.switches import enabled

MAX_DIR_FILES = 20
PARSE_TIMEOUT_SEC = 60


@dataclass(frozen=True)
class AuditLine:
    path: str
    state: str  # "ok", "missing", "empty", "invalid", "not a regular file" or "unchecked"
    detail: str
    warnings: tuple[str, ...] = ()
    size: int | None = None  # bytes, for a file that exists but did not check out
    content: dict[str, Content] | None = None  # what each file read back holds, keyed by its path, when asked


def _state(parsed: Parsed) -> str:
    if parsed.ok:
        return "ok"
    if parsed.summary == "missing":
        return "missing"
    if parsed.summary in ("a directory", "a symlink", "not a regular file"):
        return "not a regular file"
    if parsed.summary == "empty file":
        return "empty"
    return "invalid"


async def _newer_than(c: Container, zip_path: str) -> list[str]:
    folder, z = shlex.quote(posixpath.dirname(zip_path)), shlex.quote(zip_path)
    where = f"find {folder} -maxdepth 1 -type f -newer {z} ! -name {shlex.quote('*' + TEMP_MARK + '*')}"
    result = await c.exec(f"{where} -printf '%f\\n' 2>/dev/null || {where} -exec basename {{}} \\;", 30)
    return sorted({n.strip() for n in (result.get("output") or "").splitlines() if n.strip()})


async def _check_file(c: Container, d: Deliverable, workers, timeout_sec: float, content: bool = False) -> AuditLine:
    parsed = await check_issued(c, d.path, workers, timeout_sec=timeout_sec, content=content)
    state = _state(parsed)
    warnings = list(parsed.warnings)
    if state == "ok" and parsed.format == "zip":
        present = set(parsed.members) | {posixpath.basename(m) for m in parsed.members}
        missing = [m for m in d.members if m not in present]
        if missing:
            warnings.append("missing from the zip: " + ", ".join(missing))
        newer = await _newer_than(c, d.path)
        if d.members:
            newer = [n for n in newer if n in d.members]
        if newer:
            warnings.append("changed after the zip was written: " + ", ".join(newer))
    size = None
    if state in ("invalid", "empty"):
        with contextlib.suppress(Exception):
            size = (await probe(c, d.path)).size
    found = {d.path: parsed.content} if parsed.content is not None else None
    return AuditLine(d.path, state, parsed.summary, tuple(warnings), size, found)


_SCRATCH_DIRS = frozenset(("__pycache__", ".ipynb_checkpoints", "ple-outputs", "ple-tools"))
_SCRATCH_NAME = re.compile(r"(?i)\.(?:pyc|pyo|tmp|bak|swp)$|~$|^~\$|^\.DS_Store$|^Thumbs\.db$")
MAX_SCRATCH_NAMES = 10


def scratch(files: list[str]) -> list[str]:
    """The files of a directory deliverable (paths relative to it) that are left from the work, not part of it:
    bytecode and notebook caches, temporary, backup and lock files, and copies of the harness's own outputs."""
    found = []
    for f in files:
        parts = f.split("/")
        if _SCRATCH_DIRS.intersection(parts[:-1]) or _SCRATCH_NAME.search(parts[-1]):
            found.append(f)
    return found


async def _check_dir(c: Container, d: Deliverable, workers, timeout_sec: float, content: bool = False) -> AuditLine:
    info = await probe(c, d.path)
    if info.kind == "missing":
        return AuditLine(d.path, "missing", "missing")
    if info.kind == "file":  # a path with no extension may name a file as well as a folder
        return await _check_file(c, Deliverable(d.path, format_of(d.path), "file"), workers, timeout_sec, content)
    if info.kind != "dir":
        return AuditLine(d.path, "invalid", "not a folder")
    q = shlex.quote(d.path)
    listed = await c.exec(f"find {q} -maxdepth 3 -type f ! -name {shlex.quote('*' + TEMP_MARK + '*')} | sort", 30)
    files = [f for f in (listed.get("output") or "").splitlines() if f.strip()]
    if not files:
        return AuditLine(d.path, "empty", "no files")
    failures, warnings, found = [], [], {}
    for f in files[:MAX_DIR_FILES]:
        parsed = await check_issued(c, f, workers, timeout_sec=timeout_sec, content=content)
        if parsed.content is not None:
            found[f] = parsed.content
        name = posixpath.relpath(f, d.path)
        if not parsed.ok:
            failures.append(f"{name}: {parsed.summary}")
        warnings.extend(f"{name}: {w}" for w in parsed.warnings)
    if enabled("lean") and (junk := scratch([posixpath.relpath(f, d.path) for f in files])):
        shown = ", ".join(junk[:MAX_SCRATCH_NAMES]) + (
            f" and {len(junk) - MAX_SCRATCH_NAMES} more" if len(junk) > MAX_SCRATCH_NAMES else ""
        )
        warnings.append(f"scratch files a grader would also receive: {shown}; delete them")
    detail = f"{len(files)} files" + (f" (first {MAX_DIR_FILES} checked)" if len(files) > MAX_DIR_FILES else "")
    if failures:
        return AuditLine(d.path, "invalid", detail + "; " + "; ".join(failures), tuple(warnings), content=found or None)
    return AuditLine(d.path, "ok", detail, tuple(warnings), content=found or None)


async def audit(
    c: Container, manifest: Manifest, workers, *, timeout_sec: float, content: bool = False
) -> list[AuditLine]:
    """Checks every deliverable in the manifest, finishing within `timeout_sec`; with `content`, each line also
    carries what its files hold."""
    loop = asyncio.get_running_loop()
    deadline = loop.time() + timeout_sec
    lines = []
    for d in manifest.deliverables:
        left = deadline - loop.time()
        if left <= 0:
            lines.append(AuditLine(d.path, "unchecked", "not checked: out of time"))
            continue
        check = _check_dir if d.kind == "dir" else _check_file
        try:
            lines.append(await asyncio.wait_for(check(c, d, workers, min(left, PARSE_TIMEOUT_SEC), content), left))
        except TimeoutError:
            lines.append(AuditLine(d.path, "unchecked", "not checked: out of time"))
    return lines


def problems(lines: list[AuditLine]) -> list[str]:
    """Lines that are not ok, then every warning, one string each."""
    found = []
    for line in lines:
        if line.state != "ok":
            same = line.detail in (line.state, "")
            found.append(f"{line.path}: {line.state}" + ("" if same else f" ({line.detail})"))
    for line in lines:
        found.extend(f"{line.path}: {w}" for w in line.warnings)
    return found


def for_model(lines: list[AuditLine]) -> str | None:
    """The message that asks the model to fix what the audit found, or None when there is nothing to fix."""
    found = problems(lines)
    if not found:
        return None
    items = "\n".join(f"- {p}" for p in found)
    return f"Before you finish, these deliverables need attention:\n{items}\nIf a path here is not one the task asks you to produce, leave it alone.\nFix them if you can, then give your final summary."


def for_final_message(lines: list[AuditLine]) -> str:
    """The deliverables that exist, for the final message: what each holds, or its size when it did not check
    out. Graders read this, and our checker can be wrong, so its negative verdicts go only to the model; missing
    and unchecked deliverables are left out. Empty when none exists."""
    items = []
    for line in lines:
        if line.state == "ok":
            items.append(f"- {line.path}: {line.detail}")
        elif line.state == "empty" and line.size is None:
            continue  # a folder with no files in it
        elif line.state in ("invalid", "empty", "not a regular file"):
            items.append(f"- {line.path}: present" + (f", {line.size} bytes" if line.size is not None else ""))
    return "Deliverables:\n" + "\n".join(items) if items else ""
