"""One trial's engineering records, created at intake and offered to the model.

The guard calls `intake` once the manifest is known; `serve.py` asks this module for the extra system-prompt
lines, the note after the instruction, the extra tools and their answers. Every record lives in the serve
process, nothing is written to the task container, and each part sits behind its own switch. Without an
intake (the guard switched off) every function here gives the sample's behaviour: no text, no tools.
"""

import asyncio
import contextlib
import dataclasses
import hashlib
import json
import math
import os
import posixpath
import re
import shlex
import sys
import tempfile
import weakref
from dataclasses import dataclass, field
from typing import Any

import taskbridge
from ple import (
    basis,
    bounds,
    calc,
    checkers,
    checklist,
    crossfile,
    documents,
    ifcwrite,
    imports,
    kb,
    packages,
    readback,
    requirements,
    roundtrip,
    routetool,
    toolbelt,
    trace,
)
from ple.audit import AuditLine
from ple.checklist import Checklist, Name
from ple.decisions import Decision, Decisions
from ple.issue import Score
from ple.limits import holds, parse_limit, same_limit, show
from ple.manifest import Manifest
from ple.readback import Content, Table
from ple.switches import enabled
from ple.units import UnitError, convert, format_quantity, parse_quantity
from ple.workers import Workers

INTAKE_TIMEOUT_SEC = 30
MAX_FINDINGS = 25
MAX_BOUND_FILES = 10  # distinct files one pre-finish check reads for bound requirements
READ_TIMEOUT_SEC = 30
MAX_PATHS_NAMED = 3
HEADER_ROWS = 20
CHECKS_READ_BYTES = 90_000  # of new checker lines read at once: one command's output stays under 100 kB
MAX_CHECK_LINES = 2000

REQUIREMENT_LINE = (
    "- requirement: record each requirement the work must meet, with its limit, units and the document and clause"
    " it comes from. The project documents set most requirements; record those, not only what the task text"
    " states. With no table in the project, a value from engineering knowledge is recorded as an assumed"
    " requirement whose source names the table it quotes."
)
CHECK_LINE = (
    "- check: test values, or the values a deliverable reports, against a recorded requirement. Check every hard"
    " requirement before you finish, and change the work when a check fails."
)
DECIDE_LINE = (
    "- decide: record each engineering choice (a method, a size, which source governs) with why, the options it"
    " rejects, its sources and the requirement and calculation ids it feeds."
)
CALC_LINE = "- calc: compute a number with units from named inputs; each result is kept with its inputs and basis."
DOCS_LINE = (
    "- Take values only from current documents: where a document has several versions, confirm which one governs"
    " from title blocks, transmittals, addenda and RFI responses."
)

_states: "weakref.WeakKeyDictionary[Any, DomainState]" = weakref.WeakKeyDictionary()


@dataclass
class Objective:
    sense: str  # "min" or "max"
    values: list[float] = field(default_factory=list)  # one per pass: the best logged between two reads of the log


@dataclass
class DomainState:
    workdir: str
    workers: Workers
    register: documents.Register | None = None
    checklist: Checklist | None = None
    reqs: requirements.Requirements | None = None
    calcs: calc.Calculations | None = None
    decisions: Decisions | None = None
    tools: tuple[str, ...] = ()  # the uploaded packages whose self-test passed
    site: tuple[str, ...] = ()  # Python packages copied from the harness's bundle
    checks_lines: int = 0  # lines of the checker's log already read
    deliverables: tuple[tuple[str, tuple[str, ...]], ...] = ()  # each graded path with its declared zip members
    reverified: dict = field(default_factory=dict)  # (source, limit, index stamp) -> the place it is missing from
    imported: dict = field(default_factory=dict)  # (path, text digest) of each version that checked clean
    rich: dict = field(default_factory=dict)  # (worker target, file digest, arguments) -> what the worker read
    objectives: dict = field(default_factory=dict)  # name -> Objective, from the checker's log


def _log(message: str) -> None:
    print(f"ple: {message}", file=sys.stderr, flush=True)


def state_for(session) -> DomainState | None:
    return _states.get(session)


def register_for(session) -> documents.Register | None:
    """The trial's document register, for the project index to tell what each digest says; None when the document
    records are off."""
    state = _states.get(session)
    return state.register if state is not None and enabled("docs") else None


def _deliverable_paths(manifest: Manifest) -> list[str]:
    """The deliverables' paths, and each listed zip member as `archive.zip:member`."""
    paths = [d.path for d in manifest.deliverables]
    return paths + [f"{d.path}:{m}" for d in manifest.deliverables for m in d.members]


def _excluded(manifest: Manifest, workdir: str) -> list[str]:
    """Deliverable paths and their folders, except the workdir itself: the register lists inputs, not outputs."""
    root = posixpath.normpath(workdir)
    folders = [f for f in manifest.folders() if posixpath.normpath(f) != root]
    return [d.path for d in manifest.deliverables] + folders


async def intake(session, manifest: Manifest, workers: Workers) -> None:
    """Creates the trial's records; never raises (a failed step is logged and skipped)."""
    state = DomainState(session.workdir or "/", workers)
    state.deliverables = tuple((d.path, tuple(d.members)) for d in manifest.deliverables)
    _states[session] = state
    root = posixpath.normpath(state.workdir)
    if enabled("docs") and root != "/":
        try:
            register = await asyncio.wait_for(
                documents.scan(session, root, _excluded(manifest, root)), INTAKE_TIMEOUT_SEC
            )
        except taskbridge.Cancelled:
            raise
        except Exception as exc:  # noqa: BLE001 - the register is worth less than the trial
            _log(f"register skipped: {type(exc).__name__}: {exc}")
        else:
            state.register = register
            flagged = len(register.flagged())
            changes = sum(d.change_doc for d in register.docs)
            total = len(register.docs) + register.truncated
            _log(f"register: {total} files, {flagged} flagged, {changes} change documents")
    if enabled("reqs"):
        state.reqs = requirements.Requirements(state.register, root)
    if enabled("calc"):
        state.calcs = calc.Calculations()
    if enabled("ledger") and (state.reqs is not None or state.calcs is not None):
        state.decisions = Decisions()
        if state.reqs is not None:
            state.reqs.on_conflict = lambda a, b: _settled(session, state, a, b)
    if enabled("checklist"):
        try:
            state.checklist = checklist.extract(session.instruction or "", _deliverable_paths(manifest))
        except Exception as exc:  # noqa: BLE001 - the checklist is worth less than the trial
            _log(f"checklist skipped: {type(exc).__name__}: {exc}")
        else:
            _log(f"checklist: {len(state.checklist.items)} items, {len(state.checklist.names)} names")


def set_tools(session, names) -> None:
    """Notes the uploaded packages that passed their self-test, for the system prompt."""
    if (state := state_for(session)) is not None:
        state.tools = tuple(names)


def set_site(session, names) -> None:
    """Notes the Python packages copied into the container, for the system prompt."""
    if (state := state_for(session)) is not None:
        state.site = tuple(names)


def system_note(session) -> str:
    """Lines added to the system prompt for the records that are on, and for the uploaded packages; empty
    without an intake."""
    state = state_for(session)
    if state is None:
        return ""
    helpers = f"\n\n{toolbelt.note(state.tools)}" if state.tools else ""
    site = f"\n\n{packages.note(state.site)}" if state.site else ""
    return _records_note(session) + helpers + site


def _records_note(session) -> str:
    lines = []
    if enabled("reqs"):
        lines += [REQUIREMENT_LINE, CHECK_LINE]
    if enabled("calc"):
        lines.append(CALC_LINE)
    if enabled("ledger") and state_for(session).decisions is not None:
        lines.append(DECIDE_LINE)
    if enabled("docs"):
        lines.append(DOCS_LINE)
    if checkers.tool_specs(session):
        lines.append(checkers.SYSTEM_LINE)
    return "\n\nEngineering records:\n" + "\n".join(lines) if lines else ""


def intake_note(session) -> str:
    """What the register found, to follow the instruction in the first message; empty when it found nothing."""
    state = state_for(session)
    if state is None or state.register is None or not enabled("docs"):
        return ""
    note = state.register.note()
    return f"\n\n{note}" if note else ""


def record_ids(session) -> set[str]:
    """The IDs the trial's records were given: requirements, calculations, decisions and checklist items."""
    state = state_for(session)
    if state is None:
        return set()
    ids: set[str] = set()
    for records in (state.reqs, state.calcs, state.decisions):
        ids |= {r.id for r in records.items()} if records is not None else set()
    if state.checklist is not None:
        ids |= {item.id for item in state.checklist.items}
    return {i for i in ids if i}


async def deliverable_texts(session, lines) -> dict[str, str]:
    """What each deliverable file the audit read back holds, as text (a table row per line); a PDF's text comes
    from a worker when the read-back has none. Files that cannot be read are left out."""
    state = state_for(session)
    out: dict[str, str] = {}
    for line in lines or []:
        for path, content in (line.content or {}).items():
            text = content.text or ""
            rows = [" ".join(str(c) for c in row) for table in content.tables for row in table.grid]
            if not text and path.lower().endswith(".pdf") and state is not None and state.workers is not None:
                try:
                    text = await _in_worker(state, session, path, RICH_TARGETS["pdf"])
                except taskbridge.Cancelled:
                    raise
                except Exception:  # noqa: BLE001 - one file that cannot be read leaves the others
                    text = ""
            joined = "\n".join(part for part in [str(text or "")] + rows if part)
            if joined.strip():
                out[path] = joined
    return out


def wants_content(session) -> bool:
    """Whether the pre-finish audit should read back what the deliverables hold, for the checks below."""
    kinds = ("checklist", "reqs", "calc", "bounds", "provenance", "asks")
    kinds += () if enabled("shortnote") else ("docs",)
    return state_for(session) is not None and any(enabled(k) for k in kinds)


def _norm(text: str) -> str:
    return "".join(text.lower().replace("_", " ").split())


def _closest(name: str, options: list[str]) -> str | None:
    hits = {o for o in options if _norm(o) == _norm(name)}
    return hits.pop() if len(hits) == 1 else None


def _headers(tables: list[Table]) -> list[str]:
    return [cell.strip() for t in tables for row in t.grid[:HEADER_ROWS] for cell in row if cell.strip()]


def _member_view(content: Content, member: str) -> tuple[list[Table], list[str], list[str]]:
    """The tables, sheets and keys of one zip member, or of the whole file when `member` is empty."""
    if not member:
        return list(content.tables), list(content.sheets), list(content.keys)
    tables = [t for t in content.tables if t.name == member or t.name.startswith(member + ":")]
    sheets = [s.split(":", 1)[1] for s in content.sheets if s.startswith(member + ":")]
    keys = list(content.keys) if any(m == member for m, _ in content.json) else []
    return tables, sheets, keys


def _options(name: Name, tables: list[Table], sheets: list[str], keys: list[str]) -> list[str] | None:
    """What the file offers for `name`'s kind, or None when the file cannot be checked for it."""
    if name.kind == "sheet":
        return sheets or None
    if name.kind == "key":
        return [*keys, *(k.rsplit(".", 1)[-1] for k in keys)] or None
    return _headers(tables) or None


def _name_findings(names: tuple[Name, ...], contents: dict[str, Content]) -> list[str]:
    found = []
    for name in names:
        views = []
        if name.file is None:
            views = [(path, _member_view(c, "")) for path, c in contents.items()]
        else:
            path, _, member = name.file.partition(".zip:")
            path = path + ".zip" if member else name.file
            if path in contents:
                views = [(name.file, _member_view(contents[path], member))]
        offered = [(path, opts) for path, view in views if (opts := _options(name, *view)) is not None]
        if not offered or any(name.name in opts for _, opts in offered):
            continue
        paths = [p for p, _ in offered]
        where = ", ".join(paths[:MAX_PATHS_NAMED]) + (", ..." if len(paths) > MAX_PATHS_NAMED else "")
        finding = f"{where}: has no {name.kind} `{name.name}`"
        if near := _closest(name.name, [o for _, opts in offered for o in opts]):
            finding += f"; closest is `{near}`"
        found.append(finding)
    return found


def _citation_findings(
    register: documents.Register, contents: dict[str, Content], content_only: bool = False
) -> list[str]:
    """Citations of documents that are not current; with `content_only`, only those the documents' own content
    marks (a transmittal, a stamp, a title block's revision), not their names alone."""
    found = []
    sure = register.content_flagged() if content_only else set()
    for path, content in contents.items():
        for doc, reason in documents.cited(register, content.text):
            if content_only and doc not in sure:
                continue
            found.append(
                f"{path} cites {doc}, which looks superseded ({reason}); cite the current document unless the"
                " older one is meant"
            )
    return found


class _NotRead(LookupError):
    """A bound file left unread because the check already read its share of files."""


def _shown(path: str, workdir: str) -> str:
    return posixpath.relpath(path, workdir) if path.startswith(workdir.rstrip("/") + "/") else path


RICH_TARGETS = {"pdf": "workstation.readback:pdf_text", "ifc": "workstation.readback:ifc_values"}
RICH_KEPT = 64  # worker reads kept a trial


class _Versions(dict):
    """File contents keyed by path, with the bytes of the versions they were parsed from, so a reader that needs
    the file itself reads that version, not the one on disk."""

    def __init__(self, contents: dict[str, Content], raw: dict[str, bytes]):
        super().__init__(contents)
        self.raw = raw


async def _in_worker(state: DomainState, session, path: str, target: str, data: bytes | None = None, **args):
    """What `target` returns for a copy of the file at `path`, or of `data` when given; read once per version.
    Raises LookupError when it cannot be read."""
    data = await session.read_file(path) if data is None else data
    key = (target, hashlib.sha256(data).hexdigest(), tuple(sorted(args.items())))
    if key in state.rich:
        return state.rich[key]
    fd, local = tempfile.mkstemp(prefix="ple-read-", suffix=posixpath.splitext(path)[1])
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        result = await state.workers.call(target, {"path": local, **args}, timeout_sec=READ_TIMEOUT_SEC)
    finally:
        with contextlib.suppress(OSError):
            os.unlink(local)
    if not result.ok:
        raise LookupError(f"could not be read: {str(result.error)[:200]}")
    if len(state.rich) < RICH_KEPT:
        state.rich[key] = result.value
    return result.value


async def _rich(session, state: DomainState | None, path: str, member: str, selector: str, cache=None):
    """(values, header) of a location in an IFC model, read by its property sets, from the version `cache` was
    parsed from when it keeps one; None for any other file."""
    if member or state is None or state.workers is None or not enabled("richread"):
        return None
    if roundtrip.format_of(path) != "ifc" or not selector:
        return None
    data = cache.raw.get(path) if isinstance(cache, _Versions) else None
    found = await _in_worker(state, session, path, RICH_TARGETS["ifc"], data, selector=selector)
    if "error" in found:
        raise LookupError(found["error"])
    return [(str(label), str(value)) for label, value in found["values"]], selector


async def _content_at(session, state: DomainState | None, path: str, cache: dict[str, Content] | None):
    """(content, "") of the file at `path`, read once per cache, or (None, why it could not be read)."""
    content = cache.get(path) if cache is not None else None
    if content is not None:
        return content, ""
    if cache is not None and len(cache) >= MAX_BOUND_FILES:
        raise _NotRead(path)
    workers = state.workers if state is not None else None
    parsed = await roundtrip.check_issued(session, path, workers, timeout_sec=READ_TIMEOUT_SEC, content=True)
    if not parsed.ok:
        return None, parsed.summary
    content = parsed.content or Content()
    rich = enabled("richread") and workers is not None and parsed.format == "pdf" and not content.text
    if rich and parsed.summary.startswith("pdf:"):
        try:
            content = dataclasses.replace(content, text=await _in_worker(state, session, path, RICH_TARGETS["pdf"]))
        except LookupError as exc:
            return None, str(exc)
    if cache is not None:
        cache[path] = content
    return content, ""


async def _in_a_delivered_zip(session, state: DomainState | None, deliverables, raw: str, cache):
    """(path, member, content) of the one delivered zip holding a member that `raw` names, or None."""
    hits = []
    for path, _ in deliverables:
        if not path.lower().endswith(".zip"):
            continue
        content, _ = await _content_at(session, state, path, cache)
        if content is not None:
            hits += [(path, m, content) for m in readback.named(readback.members(content), raw)]
    return hits[0] if len(hits) == 1 else None


async def read_where(
    session, where: str, cache: dict[str, Content] | None = None
) -> tuple[list[tuple[str, str]], str, str]:
    """The (label, raw value) pairs at a bound location in an issued file, the header they sit under, and the
    location as it was read: `where` itself unless it named a deliverable loosely.

    A file that is missing is looked for among the deliverables and the members of the delivered zips, never
    among other files. Raises LookupError with the reason, naming what the file holds instead, when the
    location reads nothing. `cache` holds the content of files already read, keyed by path."""
    state = state_for(session)
    workdir = state.workdir if state is not None else "/"
    raw, _, selector = readback.parse_where(where)
    given = readback.split_where(where, workdir)[:2]
    resolving = enabled("resolve")  # off: a location is read only as written
    deliverables = state.deliverables if state is not None and resolving else ()
    path, member = readback.resolve_bound(*given, raw, deliverables)
    content, why = await _content_at(session, state, path, cache)
    # a deliverable named exactly is waited for where it belongs, not looked for inside another one
    lost = content is None and why == "missing" and not member and path not in {p for p, _ in deliverables}
    if resolving and lost and (found := await _in_a_delivered_zip(session, state, deliverables, raw, cache)):
        path, member, content = found
    shown = _shown(path, workdir)
    if content is None:
        if why != "missing":
            raise LookupError(f"{shown} could not be read: {why}")
        listed = ", ".join(p for p, _ in deliverables[:4])
        raise LookupError(f"{shown} is missing" + (f"; the deliverables are: {listed}" if listed else ""))
    if resolving and member and member not in readback.members(content):
        # packed under a folder, or written with one: the folders that were written must still agree
        inside = readback.named(readback.members(content), member, loosely=False)
        member = inside[0] if len(inside) == 1 else member
    try:
        found = await _rich(session, state, path, member, selector, cache)
        values, header = found or readback.locate(content, selector, member, text=enabled("richread"))
    except LookupError as exc:
        raise LookupError(f"{shown} {exc}") from None
    if (path, member) == given:
        return values, header, where
    read_at = shown + (f":{member}" if member else "") + (f"#{selector}" if selector else "")
    # a path or member that holds `#` or `:` cannot be written as a location: keep what the model wrote
    same = readback.split_where(read_at, workdir) == (path, member, selector)
    return values, header, read_at if same else where


async def _check_bound(session, req: requirements.Requirement, cache: dict[str, Content] | None = None) -> str:
    """Judges `req` on the values at its bound location; returns the reply, or raises LookupError."""
    values, header, req.where = await read_where(session, req.where, cache)
    reply = state_for(session).reqs.judge(req, values, header, at=req.where)
    req.checked_at = req.where
    return reply


async def _rejudge(session, req: requirements.Requirement, cache: dict[str, Content]) -> str | None:
    """Judges a bound requirement again on its file. One whose location cannot be read stands as not checked,
    and the reason is returned."""
    try:
        await _check_bound(session, req, cache)
    except _NotRead:
        raise
    except LookupError as exc:
        req.outcome, req.failing, req.checked_at = "", str(exc), ""
        return str(exc)
    return None


async def _requirement_finding(session, req: requirements.Requirement, cache: dict[str, Content]) -> str | None:
    """A hard requirement that is not met; a bound one is judged again on its file first. The short note leaves
    out what the model cannot act on in a deliverable: a location that could not be read or holds no numbers,
    and a requirement never checked."""
    if req.kind != "hard":
        return None
    state = state_for(session)
    if req.limit is None:
        if req.outcome == "not met" and req.checked_at.startswith("checker:"):
            return f"{req.id} not met ({req.checked_at} {req.failing})".replace(" )", ")")
        return None
    if req.status == requirements.SUPERSEDED:
        if req.superseded_by or (doc := state.reqs.superseded_source(req)) is None:
            return None
        return f"{req.id} comes from {doc}, which is not current; record the limit the current document gives"
    revisit = ", ".join(d.id for d in _feeding(state, req.id))
    revisit = f"; revisit {revisit}" if revisit else ""
    short = enabled("shortnote")
    if req.where:
        try:
            unreadable = await _rejudge(session, req, cache)
        except _NotRead:
            return None
        if unreadable is not None:
            return None if short else f"{req.id}: cannot read {req.where}: {unreadable}"
        if req.numbers == 0 and not short:
            return f"{req.id} reads no numbers at {req.where}"
        if req.outcome == "not met":
            return f"{req.id} {req.limit.text}: not met at {req.where}: {req.failing}{revisit}"
        return None
    if not req.outcome:
        return None if short else f"{req.id} {req.limit.text} has not been checked"
    if req.outcome == "not met":
        return f"{req.id} {req.limit.text}: not met when last checked ({req.checked_at}){revisit}"
    return None


async def _calc_finding(session, calcs: calc.Calculations, c: calc.Calc, cache: dict[str, Content]) -> str | None:
    """A calculation whose result differs from the one value at its bound location. The short note leaves out
    a location that could not be read or holds several values."""
    if not c.where:
        return None
    short = enabled("shortnote")
    try:
        values, header, c.where = await read_where(session, c.where, cache)
    except _NotRead:
        return None
    except LookupError as exc:
        return None if short else f"{c.id}: cannot read {c.where}: {exc}"
    if len(values) != 1:
        if short:
            return None
        return f"{c.id} binds to {len(values)} values at {c.where}; bind a calculation to one cell or key"
    return calcs.compare(c, values[0][1], header)


async def _each(records, finding) -> list[str]:
    """The findings of each record in turn; one that fails is logged and skipped, not the rest."""
    found = []
    for record in records:
        try:
            if (text := await finding(record)) is not None:
                found.append(text)
        except taskbridge.Cancelled:
            raise
        except Exception as exc:  # noqa: BLE001 - one bad record must not cost the other findings
            _log(f"finding for {record.id} skipped: {type(exc).__name__}: {exc}")
    return found


async def _requirement_findings(session, reqs: requirements.Requirements, cache: dict[str, Content]) -> list[str]:
    return await _each(reqs.items(), lambda req: _requirement_finding(session, req, cache))


async def _calc_findings(session, calcs: calc.Calculations, cache: dict[str, Content]) -> list[str]:
    return await _each(calcs.items(), lambda c: _calc_finding(session, calcs, c, cache))


async def scores(session, path: str, new: bytes, read_old) -> tuple[Score, Score]:
    """A new and an old version of a graded file ranked by the records: how many of the hard requirements bound
    to `path` each meets, counting only those both versions report the same number of values for (a part
    written so far, or a renamed column, is not compared), judged on copies so the records stay as they are.
    `read_old` gives the old version's bytes and is called only when a requirement is bound. Empty scores when
    nothing can be compared, or with the records or `rank` off."""
    state = state_for(session)
    if state is None or state.reqs is None or not (enabled("reqs") and enabled("rank")):
        return Score(), Score()
    path = posixpath.normpath(path)
    bound = [
        r
        for r in state.reqs.items()
        if r.kind == "hard"
        and r.limit is not None
        and r.where
        and r.status not in (requirements.SUPERSEDED, "conflicted", "unknown", "needs review")
        and readback.split_where(r.where, state.workdir)[0] == path
    ]
    if not bound:
        return Score(), Score()
    old = await read_old()
    form, name = roundtrip.format_of(path), posixpath.basename(path)
    caches = [_Versions({path: readback.content_of(form, data, name)}, {path: data}) for data in (new, old)]
    met, missed, compared = [0, 0], [0.0, 0.0], 0
    for req in bound:
        read = []
        for cache in caches:
            try:
                read.append(await read_where(session, req.where, cache))
            except (LookupError, _NotRead):
                break
        if len(read) < 2 or len(read[0][0]) != len(read[1][0]):
            continue
        compared += 1
        for i, (values, header, at) in enumerate(read):
            copy = dataclasses.replace(req)
            state.reqs.judge(copy, values, header, at=at)
            met[i] += copy.outcome == "met"
            missed[i] += copy.miss
    if not compared:
        return Score(), Score()
    if not enabled("objective"):
        return Score(hard_passed=met[0]), Score(hard_passed=met[1])
    return Score(hard_passed=met[0], violation=missed[0]), Score(hard_passed=met[1], violation=missed[1])


async def recheck(session, box: float) -> None:
    """Judges the bound hard requirements again on the files as they stand, so the final message reports them as
    issued; within `box` seconds, and never raises."""
    state = state_for(session)
    if state is None or state.reqs is None or not enabled("reqs") or box <= 0:
        return
    await read_checks(session)
    bound = [r for r in state.reqs.items() if r.kind == "hard" and r.limit is not None and r.where]
    if not bound:
        return

    async def one(req: requirements.Requirement) -> None:
        try:
            await _rejudge(session, req, cache)
        except _NotRead:
            # an earlier verdict says nothing sure about the file as issued
            req.outcome, req.failing, req.checked_at = "", "its file was not read back: too many bound files", ""

    cache: dict[str, Content] = {}
    try:
        await asyncio.wait_for(_each(bound, one), box)
    except taskbridge.Cancelled:
        raise
    except Exception as exc:  # noqa: BLE001 - the final message goes out with the states it has
        _log(f"requirement recheck skipped: {type(exc).__name__}: {exc}")


async def findings(session, lines: list[AuditLine]) -> list[str]:
    """What the records find wrong in the deliverables before the model finishes. The short note holds the
    kinds the model can act on, the surest first: hard requirements that are not met, calculations that differ
    from the value shown, and required names missing from the deliverables just read back. Without it the
    names come first, and the note also holds citations of documents whose names mark them as superseded and
    what could not be read or was never checked; the short note keeps only citations of documents whose own
    content marks them as superseded."""
    state = state_for(session)
    if state is None:
        return []
    contents = {path: c for line in lines for path, c in (line.content or {}).items()}
    short = enabled("shortnote")
    names, found = [], []
    if enabled("checklist") and state.checklist is not None:
        names = _name_findings(state.checklist.names, contents)
    if not short and enabled("docs") and state.register is not None:
        found += _counted(session, "superseded", _citation_findings(state.register, contents))
    cache = dict(contents)
    if enabled("reqs") and state.reqs is not None:
        await read_checks(session)
        found += await _requirement_findings(session, state.reqs, cache)
        if enabled("reverify"):
            found += _reverify_findings(session, state)
    if enabled("calc") and state.calcs is not None:
        found += await _calc_findings(session, state.calcs, cache)
    if enabled("coverage") and enabled("reqs") and state.reqs is not None:
        found += _basis_findings(session, state, contents)
    if enabled("assumptionsin") and enabled("reqs") and state.reqs is not None:
        found += _assumption_findings(state, contents)
    if enabled("bounds"):
        found += _counted(session, "outofbounds", _bounds_findings(contents))
    if enabled("crossfile"):
        found += _crossfile_findings(contents)
    if enabled("imports"):
        found += await _import_findings(session, state, contents)
    if short and enabled("docs") and state.register is not None:
        found += _counted(session, "superseded", _citation_findings(state.register, contents, content_only=True))
    return found + names if short else names + found


UNSETTLED = ("assumed", "needs review", "conflicted", "unknown")
MEMO_EXTENSIONS = (".md", ".docx", ".pdf", ".txt", ".html")
_NUMBER = re.compile(r"-?\d+(?:\.\d+)?")


def _assumption_findings(state: DomainState, contents: dict[str, Content]) -> list[str]:
    """Each assumed or unsettled requirement whose amount no memo read back states: an assumption the reader
    must be told. Nothing when no memo was read."""
    memos = [c.text or "" for path, c in contents.items() if path.lower().endswith(MEMO_EXTENSIONS)]
    if not memos:
        return []
    text = "\n".join(memos)
    found = []
    for r in state.reqs.items():
        if r.status not in UNSETTLED or r.limit is None:
            continue
        amounts = _NUMBER.findall(r.limit.text)
        if amounts and all(re.search(rf"(?<![\d.]){re.escape(a)}(?![\d])", text) for a in amounts):
            continue
        found.append(
            f"{r.id} ({r.text[:60]} {r.limit.text}) is {r.status}, but no memo states it: state the assumption,"
            " its basis and what would change it in the memo"
        )
    return found


def _counted(session, kind: str, found: list[str]) -> list[str]:
    """`found`, counted in the trial's log under `kind` when there are any."""
    if found:
        trace.note(session, kind, str(len(found)))
    return found


def _basis_findings(session, state: DomainState, contents: dict[str, Content]) -> list[str]:
    """Requirement sentences of the current basis of design whose amounts no recorded requirement and no
    deliverable states, as one finding."""
    try:
        sentences = kb.requirement_sentences(session)
        if not sentences:
            return []
        recorded = [r.limit.text for r in state.reqs.items() if r.limit is not None]
        recorded += [r.text for r in state.reqs.items()]
        cells = (cell for c in contents.values() for t in c.tables for row in t.grid for cell in row)
        delivered = "\n".join([*(c.text for c in contents.values()), *cells])
        left = basis.unanswered(sentences, recorded, delivered)
    except Exception as exc:  # noqa: BLE001 - the other findings go out without this one
        _log(f"basis coverage skipped: {type(exc).__name__}: {exc}")
        return []
    if not left:
        return []
    shown = "; ".join(f'{s.where}: "{_short(s.text, 160)}"' for s in left)
    return [f"The basis of design states requirements not in the records or the deliverables: {shown}"]


def _bounds_findings(contents: dict[str, Content]) -> list[str]:
    """Delivered values far outside the usual range of the quantity their column names: often a unit slip."""
    found = []
    for path, content in contents.items():
        try:
            found += bounds.out_of_bounds(path, content)
        except Exception as exc:  # noqa: BLE001 - one odd table must not cost the other findings
            _log(f"bounds of {path} skipped: {type(exc).__name__}: {exc}")
    return found


def _crossfile_findings(contents: dict[str, Content]) -> list[str]:
    """Values that two deliverables state differently: one of them is usually left from an earlier pass."""
    try:
        return crossfile.disagreements(contents)
    except Exception as exc:  # noqa: BLE001 - the other findings still count
        _log(f"cross-file check skipped: {type(exc).__name__}: {exc}")
        return []


async def _import_findings(session, state: DomainState, contents: dict[str, Content]) -> list[str]:
    """Python deliverables that do not compile on the task container's Python or import what it lacks. A file
    version that checks clean is not checked again; one with a finding is, since the container can gain the
    module without the file changing."""
    found = []
    for path, content in contents.items():
        if not path.lower().endswith(".py") or not content.text:
            continue
        key = (path, hashlib.sha256(content.text.encode("utf-8", "replace")).hexdigest())
        if key in state.imported:
            continue
        try:
            lines = await imports.check(session, path, content.text)
        except taskbridge.Cancelled:
            raise
        except Exception as exc:  # noqa: BLE001 - the other findings still count
            _log(f"import check of {path} skipped: {type(exc).__name__}: {exc}")
            lines = []
        if not lines:
            state.imported[key] = True
        found += lines
    return found


async def read_checks(session) -> int:
    """Takes the checker lines logged since the last read: the latest line for each recorded requirement sets
    its outcome, and each objective line adds a pass to its objective. Returns how many lines set an outcome;
    never raises."""
    state = state_for(session)
    if state is None or "ple_checks" not in state.tools or not (_reads_outcomes(state) or enabled("plateau")):
        return 0
    try:
        return await asyncio.wait_for(_read_checks(session, state), READ_TIMEOUT_SEC)
    except taskbridge.Cancelled:
        raise
    except Exception as exc:  # noqa: BLE001 - the outcomes stand as they were
        _log(f"checker log skipped: {type(exc).__name__}: {exc}")
        return 0


async def _new_check_lines(session, state: DomainState) -> list[str]:
    log = shlex.quote(posixpath.join(toolbelt.dest(), "checks.jsonl"))
    for _ in range(2):
        script = (
            f"[ -f {log} ] || exit 3; wc -l < {log};"
            f" tail -n +{state.checks_lines + 1} -- {log} | tail -n {MAX_CHECK_LINES} | tail -c {CHECKS_READ_BYTES}"
        )
        result = await session.exec(script, READ_TIMEOUT_SEC)
        if result.get("exit_code") != 0:
            return []
        head, _, body = str(result.get("output") or "").partition("\n")
        total = int(head.strip())
        if total < state.checks_lines:  # the log was written again from the start
            state.checks_lines = 0
            continue
        state.checks_lines = total
        lines = body.splitlines()
        cut = len(body.encode()) >= CHECKS_READ_BYTES
        return lines[1:] if cut else lines  # a cut leaves the first line partial
    return []


def _reads_outcomes(state: DomainState) -> bool:
    return state.reqs is not None and enabled("reqs")


def _objective(entry: dict) -> tuple[str, str, float] | None:
    """An objective line's name, sense and value; None when the line is not a well-formed objective line."""
    name, value, sense = entry.get("objective"), entry.get("value"), entry.get("sense")
    if not isinstance(name, str) or sense not in ("min", "max") or isinstance(value, bool):
        return None
    if not isinstance(value, int | float) or not math.isfinite(value):
        return None
    return name, sense, float(value)


def _add_passes(state: DomainState, found: dict[tuple[str, str], list[float]]) -> None:
    """One pass for each objective a read of the log found: its best value in its sense. A name logged with the
    other sense too is kept apart as `name (sense)`."""
    for (name, sense), values in found.items():
        mine = state.objectives.get(name)
        key = name if mine is None or mine.sense == sense else f"{name} ({sense})"
        state.objectives.setdefault(key, Objective(sense)).values.append(min(values) if sense == "min" else max(values))


async def closure(session) -> tuple[bool, list[str]] | None:
    """Whether every hard requirement that still governs passes its check, and the open ones, with the
    checker's latest lines read; None with the records or `closure` off, or when no hard requirement governs."""
    state = state_for(session)
    if state is None or state.reqs is None or not (enabled("reqs") and enabled("closure")):
        return None
    await read_checks(session)
    if not any(r.kind == "hard" and r.status != requirements.SUPERSEDED for r in state.reqs.items()):
        return None
    checker = "ple_checks" in getattr(state, "tools", ()) and enabled("checks")
    return state.reqs.closure(checker)


async def objectives(session) -> dict[str, Objective]:
    """The design objectives the model's scripts logged with the checker, each with its value per pass."""
    state = state_for(session)
    if state is None:
        return {}
    await read_checks(session)
    return dict(state.objectives)


async def _read_checks(session, state: DomainState) -> int:
    applied = bad = 0
    found: dict[tuple[str, str], list[float]] = {}
    for text in await _new_check_lines(session, state):
        try:
            entry = json.loads(text)
            if entry.get("check") == "objective":
                got = _objective(entry)
                bad += got is None
                if got is not None:
                    found.setdefault(got[:2], []).append(got[2])
                continue
            rid, passed = entry.get("rid"), entry["passed"]
        except (ValueError, KeyError, AttributeError, TypeError):
            bad += 1
            continue
        if passed is not None and not isinstance(passed, bool):
            bad += 1
            continue
        req = state.reqs.get(str(rid)) if rid and _reads_outcomes(state) else None
        if req is None or passed is None:
            continue
        judged = _judged(req, entry, passed)
        if judged is None:
            continue
        passed, detail = judged
        req.outcome = "met" if passed else "not met"
        req.checked_at = f"checker: {entry.get('check') or 'check'}"
        req.failing = "" if passed else _short(detail, 120)
        req.numbers = 1
        applied += 1
    _add_passes(state, found)
    if bad:
        _log(f"checker log: {bad} bad lines skipped")
        trace.note(session, "checks", f"{bad} bad lines skipped")
    return applied


def _judged(req: requirements.Requirement, entry: dict, passed: bool) -> tuple[bool, str] | None:
    """The verdict a checker line gives `req`: its value judged against the recorded limit when it logs one with
    a unit; the checker's own verdict when the requirement has no limit or the line used the recorded limit; None
    when the line cannot speak to the recorded limit."""
    detail = str(entry.get("detail") or "")
    if req.limit is None:
        return passed, detail
    value, unit = entry.get("value"), entry.get("unit")
    if isinstance(value, str) or (isinstance(value, int | float) and not isinstance(value, bool) and unit):
        try:
            q = parse_quantity(str(value), str(unit or ""))
            ok = holds(req.limit, q)
        except (UnitError, ValueError, ArithmeticError):
            pass
        else:
            shown = str(value) if isinstance(value, str) else f"{value:g} {unit}"
            return ok, f"{shown} {'meets' if ok else 'does not meet'} {req.limit.text}"
    try:
        same = isinstance(entry.get("limit"), str) and same_limit(parse_limit(entry["limit"]), req.limit)
    except (UnitError, ValueError, ArithmeticError):
        same = False
    return (passed, detail) if same else None


def _calc_bound(state: DomainState) -> str:
    """The note on a calculation just recorded whose result lies outside the usual range of its quantity."""
    try:
        made = state.calcs.items()[-1]
        note = bounds.check_value(made.label, convert(made.result, made.unit or "1"), made.unit)
    except Exception as exc:  # noqa: BLE001 - the calculation is recorded whatever this says
        _log(f"calc bound skipped: {type(exc).__name__}: {exc}")
        return ""
    return f"; {note}: check the inputs' units" if note else ""


REVERIFY_LINE = (
    "{rid}'s limit `{limit}` is not in {where}, the source it cites; read the clause again and correct {rid} or"
    " its source."
)


def _reverify_findings(session, state: DomainState, most: int = 5) -> list[str]:
    """Hard requirements whose limit the place their source cites does not state, at most `most`."""
    out = []
    try:
        stamp = kb.stamp(session)
        for req in state.reqs.items():
            if req.kind != "hard" or req.limit is None or not req.source or req.status != "confirmed":
                continue  # an inferred or assumed limit is not stated by its source
            key = (req.source, req.limit.text, stamp)
            if key not in state.reverified:
                state.reverified[key] = _missing_from(session, req)
            if (where := state.reverified[key]) is not None:
                out.append(REVERIFY_LINE.format(rid=req.id, limit=req.limit.text, where=where))
                if len(out) >= most:
                    break
    except Exception as exc:  # noqa: BLE001 - a finding is worth less than the trial
        _log(f"re-check skipped: {type(exc).__name__}: {exc}")
    return out


def _missing_from(session, req: requirements.Requirement) -> str | None:
    """The place `req`'s source cites when no place it cites states the limit's amounts; None when one does, or
    when the places cannot be read whole."""
    amounts = basis.quantities(req.limit.text)
    readings = kb.source_texts(session, req.source) if amounts else None
    if not readings:
        return None
    if any(all(basis.mentions(text, a.quantity, a.text) for a in amounts) for _, text in readings):
        return None
    return readings[0][0]


def final_block(session) -> str:
    """The hard requirements and where each stands, then the decisions, for the final message; empty when there
    are none. A part that cannot be made is left out (the final message must go out whatever happens here)."""
    state = state_for(session)
    if state is None:
        return ""
    parts = []
    if getattr(state, "reqs", None) is not None and enabled("reqs"):
        checker = "ple_checks" in getattr(state, "tools", ()) and enabled("checks")
        block = lambda: state.reqs.final_block(reasons=not enabled("shortnote"), checker=checker)
        parts.append(_part("requirement block", block))
    if enabled("finalmap"):
        if getattr(state, "calcs", None) is not None and enabled("calc"):
            parts.append(_part("key results", lambda: state.calcs.key_results()))
        if getattr(state, "reqs", None) is not None and enabled("reqs"):
            parts.append(_part("requirement places", lambda: state.reqs.placed()))
            parts.append(_part("assumptions", lambda: state.reqs.assumptions()))
    if getattr(state, "decisions", None) is not None and enabled("ledger"):
        parts.append(_part("decision block", state.decisions.block))
    return "\n".join(p for p in parts if p)


def _part(what: str, make) -> str:
    try:
        return make()
    except Exception as exc:  # noqa: BLE001 - the final message goes out without this part
        _log(f"{what} skipped: {type(exc).__name__}: {exc}")
        return ""


def _why_unchecked(req: requirements.Requirement) -> str | None:
    if req.kind != "hard" or req.limit is None or req.outcome:
        return None
    if req.failing:
        return req.failing
    if req.checked_at == "given values":
        return "no numbers among the given values"
    return f"no numbers at {req.checked_at}" if req.checked_at else "never checked"


def unchecked(session) -> list[str]:
    """Each hard requirement that stands as not checked, with the reason, for the trial's log."""
    state = state_for(session)
    if state is None or state.reqs is None or not enabled("reqs"):
        return []
    return [f"{r.id}: {why}" for r in state.reqs.items() if (why := _why_unchecked(r)) is not None]


def findings_note(found: list[str]) -> str:
    """The findings, for the pre-finish note; empty when there are none."""
    if not found:
        return ""
    lines = [f"- {f}" for f in found[:MAX_FINDINGS]]
    if len(found) > MAX_FINDINGS:
        lines.append(f"- and {len(found) - MAX_FINDINGS} more")
    body = "\n".join(lines)
    return (
        f"These checks on your {'' if enabled('shortnote') else 'records and '}deliverables found problems:\n{body}\n"
        "Fix them if they are real; ignore any that do not apply."
    )


DIGEST_HEAD = "Records the harness keeps (they survive this compaction):"
DIGEST_TEXT = 60  # characters of a requirement's or an ask's text shown


def _clip(text: str, most: int = DIGEST_TEXT) -> str:
    text = " ".join(str(text).split())
    return text if len(text) <= most else text[: most - 1] + "…"


def _status(r: requirements.Requirement) -> str:
    """How far a requirement governs, when not confirmed: "conflicted with R7", "assumed", "needs review"."""
    if r.status == "confirmed":
        return ""
    if r.status == "conflicted" and r.conflicts:
        return f" (conflicted with {', '.join(_clip(c, 20) for c in r.conflicts)})"
    return f" ({_clip(r.status, 20)})"


def _requirement_line(r: requirements.Requirement) -> str:
    rid = _clip(r.id, 20)
    if r.status == requirements.SUPERSEDED or r.superseded_by:
        why = _clip(r.superseded_by.split(" (")[0], 30) if r.superseded_by else "superseded"
        tail = "" if r.superseded_by else " (its source is not current)"
        return f"- {rid} {why}: {_clip(r.text)}{tail}"
    line = f"- {rid} {r.kind}{_status(r)} {_clip(r.text)}" + (f" {_clip(r.limit.text, 30)}" if r.limit else "")
    return line + (f" ({_clip(r.source, 80)})" if r.source else "") + (f" {_clip(r.outcome, 20)}" if r.outcome else "")


def _latest_calcs(state: DomainState) -> list:
    """The latest calculation for each label, newest first."""
    if state.calcs is None or not enabled("calc"):
        return []
    latest = {}
    for c in state.calcs.items():
        latest.pop(c.label, None)
        latest[c.label] = c
    return list(reversed(latest.values()))


def records_digest(session, most: int = 3000) -> str:
    """The engineering records in short lines, for the notes that replace old turns: hard requirements, the
    latest calculations, decisions, the other requirements, then the instruction's asks (the instruction itself
    stays in the conversation); at most `most` characters, with the number left out. Empty when there are no
    records."""
    state = state_for(session)
    if state is None:
        return ""
    reqs = state.reqs.items() if state.reqs is not None and enabled("reqs") else []
    groups = [
        [_requirement_line(r) for r in reqs if r.kind == "hard"],
        [f"- {c.id} {_clip(c.label)} = {format_quantity(c.result, c.unit)}" for c in _latest_calcs(state)],
        [
            f"- {d.id} {_clip(d.question)} -> {_clip(d.choice)}"
            for d in (state.decisions.items() if state.decisions is not None and enabled("ledger") else [])
        ],
        [_requirement_line(r) for r in reqs if r.kind != "hard"],
        [f"- {_clip(i.id, 20)} {_clip(i.text)}" for i in state.checklist.items]
        if state.checklist and enabled("checklist")
        else [],
    ]
    lines = [line for group in groups for line in group]
    if not lines:
        return ""
    kept, size, room = [DIGEST_HEAD], len(DIGEST_HEAD), most - 40  # room for the line that counts the rest
    for line in lines:
        if size + 1 + len(line) > room:
            break
        kept.append(line)
        size += 1 + len(line)
    if left := len(lines) - (len(kept) - 1):
        kept.append(f"- and {left} more records not shown")
    return "\n".join(kept)


_digest_once: "weakref.WeakSet" = weakref.WeakSet()  # sessions whose next compaction is a stage's own


def digest_next_compaction(session) -> None:
    """Makes the next compaction carry the records digest even with the `digest` switch off: a stage
    compaction replaces the reading the records came from."""
    _digest_once.add(session)


def compaction_note(session) -> str:
    """The records digest to follow the notes that replace old turns, with the blank line before it; empty with
    the `digest` switch off (unless a stage compaction asked for it), without records, or when it cannot be
    built."""
    once = session in _digest_once
    _digest_once.discard(session)
    if not (enabled("digest") or once):
        return ""
    try:
        digest = records_digest(session)
    except Exception as exc:  # noqa: BLE001 - the notes go out without the records
        _log(f"records digest skipped: {type(exc).__name__}: {exc}")
        return ""
    return "\n\n" + digest if digest else ""


def basis_gaps(session, most: int = 6) -> list[str]:
    """What the basis still lacks: each hard requirement recorded without a limit, then each ask with a number
    on the task's own list that no requirement restates; empty with the records off."""
    state = state_for(session)
    if state is None or state.reqs is None or not enabled("reqs"):
        return []
    reqs = [r for r in state.reqs.items() if r.status != requirements.SUPERSEDED]
    gaps = [f"{r.id} ({r.text[:80]}) has no limit" for r in reqs if r.kind == "hard" and r.limit is None]
    if state.checklist is not None and enabled("checklist"):
        recorded = [requirements.content_words(r.text) for r in reqs]
        for item in state.checklist.items:
            words = requirements.content_words(item.text)
            if not re.search(r"\d", item.text) or not words:
                continue
            if not any(2 * len(words & said) >= len(words) for said in recorded):
                gaps.append(f"ask {item.id} ({item.text[:80]}) has no requirement")
    return gaps[:most]


def documents_gaps(session, most: int = 6) -> list[str]:
    """The document families whose current version is not settled; empty with document control off."""
    state = state_for(session)
    if state is None or state.register is None or not enabled("docs"):
        return []
    return state.register.open_questions()[:most]


async def never_checked(session, box: float, most: int = 6) -> list[str]:
    """Each hard requirement with a limit that has never been checked, after the harness checks those bound to
    a deliverable on the files as they stand; empty with the records off."""
    state = state_for(session)
    if state is None or state.reqs is None or not enabled("reqs"):
        return []
    await recheck(session, box)
    skip = (requirements.SUPERSEDED, "conflicted", "unknown", "needs review")
    found = [
        f"{r.id} ({r.text[:60]})"
        for r in state.reqs.items()
        if r.kind == "hard" and r.limit is not None and not r.outcome and r.status not in skip
    ]
    return found[:most]


def _ocr_note(session, state: DomainState, args: dict) -> str:
    """Marks a requirement inferred when the page its source cites was read by OCR and the model has not seen
    that page as an image; the line saying so, or ""."""
    req = state.reqs.get(args.get("id")) if enabled("ocrinferred") and state.register is not None else None
    if req is None or req.status != "confirmed" or not req.source:
        return ""
    part = requirements.cited_part(req.source)
    for ref in requirements.source_files(req.source):
        doc = state.register.find(ref)
        if doc is not None and kb.read_by_ocr(session, doc.path, part) and not kb.viewed(session, doc.path, part):
            req.status = "inferred"
            trace.note(session, "ocr-inferred", f"{req.id} {doc.path}")
            where = f"{doc.path} {part}" if part else doc.path
            return (
                f"\n- source {where} was read by OCR, so {req.id} is recorded as inferred: confirm the value on the"
                " page image (kb_view_page) before you rely on it"
            )
    return ""


def coverage_note(session) -> str:
    """The coverage pass over the task's own list of asks; empty when the task lists fewer than two."""
    state = state_for(session)
    if state is None or state.checklist is None or not enabled("checklist"):
        return ""
    return checklist.coverage_note(state.checklist)


def _tool(name: str, description: str, required: list[str], **properties: dict) -> dict:
    """A function-tool definition in the sample's format."""
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": description,
            "parameters": {"type": "object", "properties": properties, "required": required},
        },
    }


def _text(description: str, **extra) -> dict:
    return {"type": "string", "description": description, **extra}


REQUIREMENT_TOOL = _tool(
    "requirement",
    "Record or update one requirement the work must meet.",
    ["id", "text"],
    id=_text("A short id such as R1."),
    text=_text("The requirement in words."),
    limit=_text(
        "The limit with units, such as `<= 3 %`, `>= 12 in`, `= 480 V ± 5 %`, `between 10 ft and 20 ft`,"
        " `count = 24` or `sum <= 150000 USD`. Leave it out when the requirement has no number."
    ),
    kind=_text("default hard", enum=list(requirements.KINDS)),
    source=_text("Document path and page, section or clause, or `instruction` for the task's own words."),
    status=_text("default confirmed", enum=list(requirements.STATUSES)),
    where=_text(
        "Where a deliverable reports the value: `path#column`, `path#Sheet:column`, `path#Sheet!B7`,"
        " `path#key.sub`, or `file.zip:member.csv#column`."
    ),
    same_as=_text(
        "The id of a requirement this one restates from another document; the harness compares their limits and"
        " records which governs."
    ),
)
PLAIN_REQUIREMENT_TOOL = {
    "type": "function",
    "function": {
        **REQUIREMENT_TOOL["function"],
        "parameters": {
            **REQUIREMENT_TOOL["function"]["parameters"],
            "properties": {
                k: v for k, v in REQUIREMENT_TOOL["function"]["parameters"]["properties"].items() if k != "same_as"
            },
        },
    },
}
CHECK_TOOL = _tool(
    "check",
    "Check values against a recorded requirement. Without values, the harness reads them from the requirement's"
    " `where` in the issued deliverable.",
    ["id"],
    id=_text("The requirement's id."),
    values={"type": "array", "items": {"type": "string"}, "description": "Values with units, such as `2.8 %`."},
)
CALC_CHECK_TOOL = _tool(
    "check",
    "Check values against a recorded requirement: given values, or a recorded calculation's result (calc). Without"
    " either, the harness reads them from the requirement's `where` in the issued deliverable.",
    ["id"],
    id=_text("The requirement's id."),
    values={"type": "array", "items": {"type": "string"}, "description": "Values with units, such as `2.8 %`."},
    calc=_text("A recorded calculation's id, such as K3: its result is the value checked."),
)


DECIDE_TOOL = _tool(
    "decide",
    "Record or update one engineering decision with its evidence. A failing check names the decisions that feed"
    " it, and a conflict between two requirements that no order of precedence settles is decided here.",
    ["question", "choice"],
    question=_text("What was decided, as a question, such as `Which conductor size for feeder F-2?`."),
    choice=_text("The choice made; for a conflict, the id of the requirement that governs."),
    why=_text("The evidence or reason."),
    rejected={"type": "array", "items": {"type": "string"}, "description": "Options considered and rejected."},
    sources={"type": "array", "items": {"type": "string"}, "description": "Documents and clauses relied on."},
    feeds={
        "type": "array",
        "items": {"type": "string"},
        "description": "Ids of the requirements and calculations this decision feeds, such as R3 or C2.",
    },
    id=_text("A decision's id, such as D2, to update it."),
)
CALC_TOOL = _tool(
    "calc",
    "Compute a number with units from named inputs, and keep it with its inputs and basis.",
    ["label", "expression"],
    label=_text("What it computes."),
    expression=_text(
        "Arithmetic on the input names, such as `2 * L * I * R`; functions sqrt, abs, min, max, log, log10, exp,"
        " sin, cos, tan, asin, acos, atan, and pi."
    ),
    inputs={
        "type": "array",
        "items": {"type": "string"},
        "description": "Each input as `name = value with units`, such as `L = 250 ft`.",
    },
    unit=_text("The unit for the result."),
    source=_text("Formula or clause it follows."),
    where=_text("Where a deliverable reports the result (one cell or key; same forms as the requirement tool)."),
)
CALC_SHEET_TOOL = _tool(
    "calc_sheet",
    "Write the recorded calculations as a calc sheet: id, description, formula, inputs with units, the clause or"
    " formula each follows, and result. A deliverable path is written as any deliverable write is.",
    ["save_to"],
    save_to=_text("The path to write, such as `calcs/feeder_calcs.md`."),
    ids={"type": "array", "items": {"type": "string"}, "description": "Calculation ids to include; default all."},
    format={
        "type": "string",
        "enum": ["md", "csv"],
        "description": "md (a Markdown table) or csv; default from save_to.",
    },
)


def tool_specs(session) -> list[dict]:
    """The record tools offered to the model, in the sample's tool format."""
    state = state_for(session)
    if state is None:
        return []
    specs = []
    if enabled("reqs") and state.reqs is not None:
        check = CALC_CHECK_TOOL if enabled("calccheck") and enabled("calc") else CHECK_TOOL
        specs += [REQUIREMENT_TOOL if enabled("authority") else PLAIN_REQUIREMENT_TOOL, check]
    if enabled("calc") and state.calcs is not None:
        specs.append(CALC_TOOL)
        if enabled("calcsheet"):
            specs.append(CALC_SHEET_TOOL)
    if enabled("ledger") and state.decisions is not None:
        specs.append(DECIDE_TOOL)
    paths = [path for path, _ in state.deliverables]
    serve_side = (
        (ifcwrite.tool_specs(session, paths) + routetool.tool_specs(session, state.workers)) if state.workers else []
    )
    return specs + checkers.tool_specs(session) + serve_side


async def call(session, name: str, args: dict) -> str | None:
    """Runs a record tool and returns its answer, or None when `name` is not one; never raises."""
    state = state_for(session)
    if state is None or name not in {s["function"]["name"] for s in tool_specs(session)}:
        return None
    if not isinstance(args, dict):
        return "error: arguments must be an object"
    try:
        return await _run(session, state, name, args)
    except taskbridge.Cancelled:
        raise
    except Exception as exc:  # noqa: BLE001 - a record tool must never end the trial
        _log(f"{name} failed: {type(exc).__name__}: {exc}")
        return f"error: {name} could not run: {type(exc).__name__}: {exc}"


async def _run(session, state: DomainState, name: str, args: dict) -> str | None:
    if name == "checker":
        return await checkers.call(session, args)
    if name == "requirement":
        reply = state.reqs.record(args)
        if "self-test disagrees" in reply:
            trace.note(session, "downgraded", str(args.get("id") or "")[:40])
        return reply + _ocr_note(session, state, args)
    if name == "check" and args.get("calc") and enabled("calccheck") and state.calcs is not None:
        await read_checks(session)  # earlier checker lines first, so they never undo this check
        return _check_calc(state, args)
    if name == "check":
        await read_checks(session)  # earlier checker lines first, so they never undo this check
        req = state.reqs.get(args.get("id"))
        if req is not None and req.limit is not None and req.where and not requirements.values_of(args.get("values")):
            try:
                reply = await _check_bound(session, req)
            except LookupError as exc:
                return f"error: cannot read {req.where}: {exc}"
        else:
            reply = state.reqs.check_values(args)
        if req is None or reply.startswith("error"):
            return reply
        if req.status == requirements.SUPERSEDED:
            why = req.superseded_by or "from a document that is not current"
            return f"{reply}\n{req.id} is {why}; its limit does not govern."
        if req.outcome == "not met" and (feeding := _feeding(state, req.id)):
            shown = ", ".join(f"{d.id} ({_short(f'{d.question} {d.choice}')})" for d in feeding)
            return f"{reply}\nDecisions that feed {req.id}: {shown}. Revisit them before retrying."
        return reply
    if name == "calc":
        reply = state.calcs.run(args)
        return reply if reply.startswith("error") or not enabled("calcbounds") else reply + _calc_bound(state)
    if name == "decide":
        return _decide(state, args)
    if name == "route":
        trace.note(session, "route", str(len(args.get("requests") or [])))
        return await routetool.call(session, state.workers, args)
    if name == "ifc_write":
        trace.note(session, "ifcwrite", str(args.get("save_to") or "")[-80:])
        return await ifcwrite.call(session, state.workers, args)
    if name == "calc_sheet":
        return await _calc_sheet(session, state, args)
    return None


async def _calc_sheet(session, state: DomainState, args: dict) -> str:
    save_to = args.get("save_to")
    if not isinstance(save_to, str) or not save_to.strip():
        return "error: save_to must be a path"
    save_to = save_to.strip()
    fmt = args.get("format") or ("csv" if save_to.lower().endswith(".csv") else "md")
    if fmt not in ("md", "csv"):
        return "error: format must be md or csv"
    ids = args.get("ids")
    if isinstance(ids, str):
        ids = [i for i in re.split(r"[,\s]+", ids) if i]
    if ids is not None and not (isinstance(ids, list) and all(isinstance(i, str) for i in ids)):
        return "error: ids must be a list of calculation ids"
    if not state.calcs.items():
        return "error: no calculation is recorded yet; record each with calc first"
    known = {c.id for c in state.calcs.items()}
    if ids and (unknown := [i for i in ids if i.strip().upper() not in known]):
        return f"error: no calculation {', '.join(unknown)}; recorded: {', '.join(sorted(known))}"
    text = state.calcs.sheet(ids or None, fmt)
    n = len(ids) if ids else len(known)
    what = f"calc sheet of {n} calculation{'s' if n != 1 else ''}"
    target = posixpath.normpath(posixpath.join(session.workdir, save_to))
    from ple import guard  # the guard imports this module

    desk = guard.desk_for(session)
    if desk is not None and desk.covers(target):
        return f"{what}: {(await desk.offer(target, text.encode())).reason}"
    await session.write_file(target, text)
    return f"{what} saved to {target}"


def _short(text: str, most: int = 80) -> str:
    return text if len(text) <= most else text[: most - 1] + "…"


def _feeding(state: DomainState, rid: str) -> list[Decision]:
    if state.decisions is None or not enabled("ledger"):
        return []
    return state.decisions.feeding(rid)


def _supersede(state: DomainState, winner: requirements.Requirement, loser: requirements.Requirement, why: str):
    """Settles a conflict: `loser` no longer governs, and `winner` gets back its own status once none of its
    conflicts is open."""
    loser.status, loser.superseded_by = requirements.SUPERSEDED, f"superseded by {winner.id} ({why})"
    if winner.superseded_by:
        winner.status, winner.superseded_by = winner.stated, ""
    partners = [state.reqs.get(c) for c in winner.conflicts]
    if winner.status == "conflicted" and all(p is None or p.status == requirements.SUPERSEDED for p in partners):
        winner.status = winner.stated


_INSTRUCTION = re.compile(r"(?i)\s*`?(?:the\s+)?(?:task(?:'s)?\s+)?instruction`?\.?\s*")


def _stated_order(state: DomainState, ka: str, kb_: str) -> tuple[int, str] | None:
    """The order the project's own precedence clause gives two kinds of document; None when no clause ranks both
    or the clauses disagree."""
    if not enabled("clauseorder") or ka == kb_:
        return None
    verdicts = set()
    where = ""
    for at, kinds in state.register.precedence_orders():
        if ka in kinds and kb_ in kinds:
            verdicts.add(1 if kinds.index(ka) < kinds.index(kb_) else -1)
            where = where or at
    if len(verdicts) != 1:
        return None
    order = verdicts.pop()
    win, lose = (ka, kb_) if order > 0 else (kb_, ka)
    return order, f"the project's order of precedence in {where} puts {win} before {lose}"


def _settled(session, state: DomainState, a: requirements.Requirement, b: requirements.Requirement) -> str:
    """`_settle`, with each conflict an order of precedence settles counted in the trial's log."""
    reply = _settle(state, a, b)
    if reply.startswith((f"{a.id} governs over ", f"{b.id} governs over ")):
        trace.note(session, "settled", reply.split(" (", 1)[0])
    return reply


def _settle(state: DomainState, a: requirements.Requirement, b: requirements.Requirement) -> str:
    """Two requirements that restate one another with different limits: the order of precedence of their
    sources decides which governs; a tie leaves both conflicted and asks the model to decide."""
    fa, fb = state.reqs.source_facts(a), state.reqs.source_facts(b)
    clauses = state.register.precedence_clauses() if state.register is not None else []
    told = (_INSTRUCTION.fullmatch(a.source or "") is not None, _INSTRUCTION.fullmatch(b.source or "") is not None)
    if told[0] != told[1]:
        order, why = (1 if told[0] else -1), "the task instruction comes first"
    elif fa is None or fb is None:
        order, why = 0, "a source is not a project document"
    elif "standard" in (fa.kind, fb.kind):
        order, why = 0, "a published standard is not ranked against project documents"
    elif unknown := [r.source.split()[0] for r, f in ((a, fa), (b, fb)) if f.kind in ("other", "")]:
        order, why = 0, f"the kind of document {unknown[0]} is not known"
    elif clauses and (stated := _stated_order(state, fa.kind, fb.kind)) is not None:
        order, why = stated
    elif clauses:
        order, why = 0, f"the project states its own order of precedence in {', '.join(clauses[:2])}"
    else:
        order, why = documents.precedence(fa, fb)
    if order == 0:
        a.status = b.status = "conflicted"
        made = state.decisions.add_open(a.id, b.id, why, (a.source, b.source))
        return (
            f"{a.id} and {b.id} disagree: {a.limit.text} against {b.limit.text}, and no order of precedence settles"
            f" it ({why}); decide which governs and name its id in choice ({made.id})"
        )
    winner, loser = (a, b) if order > 0 else (b, a)
    _supersede(state, winner, loser, why)
    made = state.decisions.add_precedence(winner.id, loser.id, why, (winner.source, loser.source))
    return f"{winner.id} governs over {loser.id} ({why}); {loser.id} is now superseded ({made.id})"


def _check_calc(state: DomainState, args: dict) -> str:
    """Checks a recorded calculation's result against a requirement; the calculation is the check's input."""
    cid = str(args.get("calc") or "").strip().upper()
    calc = next((c for c in state.calcs.items() if c.id == cid), None)
    if calc is None:
        known = ", ".join(c.id for c in state.calcs.items()) or "none"
        return f"error: no calculation {cid}; recorded: {known}"
    value = show(calc.result, calc.unit) if calc.unit else f"{calc.result.si:g}"
    reply = state.reqs.check_values({"id": args.get("id"), "values": [value]})
    if reply.startswith("error"):
        return reply
    req = state.reqs.get(args.get("id"))
    req.checked_at = f"calc {calc.id}"
    return f"{reply} (from {calc.id} ({calc.label}))"


def _decide(state: DomainState, args: dict) -> str:
    """Records a decision; one that settles a conflict marks the requirement its choice does not name as
    superseded."""
    reply = state.decisions.decide(args)
    made = state.decisions.last
    if reply.startswith("error") or made is None or not made.between or state.reqs is None:
        return reply
    named = [r for r in made.between if re.search(rf"(?<![\w-]){re.escape(r)}(?![\w-])", made.choice, re.IGNORECASE)]
    if len(named) != 1:
        return f"{reply} Name one of {', '.join(made.between)} in choice to settle the conflict."
    winner = state.reqs.get(named[0])
    loser = state.reqs.get(next(r for r in made.between if r != named[0]))
    if winner is None or loser is None:
        return reply
    _supersede(state, winner, loser, f"decision {made.id}")
    return f"{reply} {loser.id} is now superseded by {winner.id}."
