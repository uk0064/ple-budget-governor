"""Reads deliverables back and checks their structure: the format parses, the shape is sane, no placeholders.

Parsing is pure standard library and runs inside a worker, so a malformed or hostile file can only fail a step.
"""

import ast
import collections
import contextlib
import csv
import dataclasses
import io
import json
import os
import re
import tempfile
import zipfile
from dataclasses import dataclass
from pathlib import PurePosixPath
from xml.etree import ElementTree

from ple.container import Container, probe
from ple.readback import Content, UnsafeXml, content_from_dict, content_of
from ple.readback import local as _local
from ple.readback import safe_xml as _xml
from ple.switches import enabled

HEADER_ONLY = "only one row: a header with no data under it"
MAX_READ_BYTES = 10_000_000
MAX_ZIP_BYTES = 1 << 30
MAX_ZIP_MEMBERS = 10_000
MAX_MEMBER_PARSE_BYTES = 50_000_000
PLACEHOLDERS = re.compile(r"\b(TBD|TODO|FIXME|NaN)\b|(?i:lorem ipsum)")

_FORMATS = {
    ".zip": "zip",
    ".xlsx": "xlsx",
    ".xlsm": "xlsx",
    ".docx": "docx",
    ".pdf": "pdf",
    ".csv": "csv",
    ".json": "json",
    ".md": "text",
    ".txt": "text",
    ".py": "python",
    ".ifc": "ifc",
    ".dxf": "dxf",
}


@dataclass(frozen=True)
class Parsed:
    ok: bool
    format: str
    summary: str
    warnings: tuple[str, ...] = ()
    members: tuple[str, ...] = ()
    content: Content | None = None  # tables, keys and text, read only when asked
    judged: bool = True  # False when the failure says nothing against the file: not fetched, over a limit, or text
    # in another encoding
    broken: tuple[str, ...] = ()  # of a package that opens: the members that are empty or do not open


def format_of(path: str) -> str | None:
    return _FORMATS.get(PurePosixPath(path).suffix.lower())


def placeholder_warning(text: str) -> str | None:
    counts = collections.Counter(
        "lorem ipsum" if m.group(0).lower() == "lorem ipsum" else m.group(0) for m in PLACEHOLDERS.finditer(text)
    )
    if not counts:
        return None
    return "placeholder values: " + ", ".join(f"{value} ({n})" for value, n in counts.most_common())


def _with_placeholders(fmt: str, summary: str, text: str, warnings: list[str] | None = None) -> "Parsed":
    found = list(warnings or [])
    if warning := placeholder_warning(text):
        found.append(warning)
    return Parsed(True, fmt, summary, tuple(found))


def _decode(fmt: str, data: bytes) -> str | Parsed:
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        # JSON and Python source are UTF-8 by definition; the other formats may come in another encoding
        judged = fmt in ("json", "python")
        return Parsed(False, fmt, f"not UTF-8 text: {exc.reason} at byte {exc.start}", judged=judged)


def _csv(data: bytes) -> Parsed:
    text = _decode("csv", data)
    if isinstance(text, Parsed):
        return text
    try:
        rows = list(csv.reader(io.StringIO(text)))
    except csv.Error as exc:
        return Parsed(False, "csv", f"csv: {exc}")
    rows = [r for r in rows if r]
    if not rows:
        return Parsed(False, "csv", "csv: no rows")
    width = len(rows[0])
    ragged = [f"row {i} has {len(r)} fields, the header has {width}" for i, r in enumerate(rows, 1) if len(r) != width]
    warnings = ragged[:5] + ([f"{len(ragged) - 5} more ragged rows"] if len(ragged) > 5 else [])
    if len(rows) == 1 and width > 1 and enabled("headeronly"):
        warnings.append(HEADER_ONLY)
    return _with_placeholders("csv", f"csv: {len(rows)} rows, {width} columns", text, warnings)


def _json(data: bytes) -> Parsed:
    text = _decode("json", data)
    if isinstance(text, Parsed):
        return text
    try:
        value = json.loads(text)
    except ValueError as exc:
        return Parsed(False, "json", f"json: {exc}")
    if isinstance(value, dict):
        shape = f"object with {len(value)} keys"
    elif isinstance(value, list):
        shape = f"array of {len(value)} items"
    else:
        shape = type(value).__name__
    return _with_placeholders("json", f"json: {shape}", text)


def _text(data: bytes) -> Parsed:
    text = _decode("text", data)
    if isinstance(text, Parsed):
        return text
    return _with_placeholders("text", f"text: {len(text.splitlines())} lines", text)


def _python(data: bytes, name: str) -> Parsed:
    text = _decode("python", data)
    if isinstance(text, Parsed):
        return text
    try:
        ast.parse(text, filename=name or "<deliverable>")
    except SyntaxError as exc:
        return Parsed(False, "python", f"python: syntax error at line {exc.lineno}: {exc.msg}")
    return Parsed(True, "python", f"python: {len(text.splitlines())} lines")


def _pdf(data: bytes) -> Parsed:
    if not data.startswith(b"%PDF-"):
        return Parsed(False, "pdf", "not a PDF: no %PDF- header")
    if b"%%EOF" not in data[-2048:]:
        return Parsed(False, "pdf", "pdf: no %%EOF marker at the end (truncated?)")
    return Parsed(True, "pdf", f"pdf: {len(data)} bytes")


def _ifc(data: bytes) -> Parsed:
    text = _decode("ifc", data)
    if isinstance(text, Parsed):
        return text
    stripped = text.strip()
    if not stripped.startswith("ISO-10303-21;") or "HEADER;" not in text or "DATA;" not in text:
        return Parsed(False, "ifc", "not an IFC (STEP) file: missing ISO-10303-21, HEADER or DATA")
    if not stripped.endswith("END-ISO-10303-21;"):
        return Parsed(False, "ifc", "ifc: no END-ISO-10303-21; at the end (truncated?)")
    schema = re.search(r"FILE_SCHEMA\s*\(\s*\(\s*'([^']*)'", text)
    entities = sum(1 for line in text.splitlines() if line.lstrip().startswith("#"))
    return Parsed(True, "ifc", f"ifc: {schema.group(1) if schema else 'unknown schema'}, {entities} entities")


def _dxf(data: bytes) -> Parsed:
    if data.startswith(b"AutoCAD Binary DXF"):
        return Parsed(True, "dxf", f"dxf: binary, {len(data)} bytes")
    text = _decode("dxf", data)
    if isinstance(text, Parsed):
        return text
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if "SECTION" not in lines:
        return Parsed(False, "dxf", "not a DXF file: no SECTION")
    if lines[-1] != "EOF":
        return Parsed(False, "dxf", "dxf: does not end with EOF (truncated?)")
    return Parsed(True, "dxf", f"dxf: {len(lines)} lines")


def _open_zip(fmt: str, data: bytes) -> zipfile.ZipFile | Parsed:
    try:
        zf = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile:
        return Parsed(False, fmt, f"not a {fmt} file: not a zip archive")
    infos = zf.infolist()
    total = sum(i.file_size for i in infos)
    if total > MAX_ZIP_BYTES:
        return Parsed(False, fmt, f"{fmt}: zip expands to {total} bytes (more than {MAX_ZIP_BYTES})", judged=False)
    if len(infos) > MAX_ZIP_MEMBERS:
        more = f"{fmt}: zip has {len(infos)} members (more than {MAX_ZIP_MEMBERS})"
        return Parsed(False, fmt, more, judged=False)
    return zf


def _xlsx(data: bytes) -> Parsed:
    zf = _open_zip("xlsx", data)
    if isinstance(zf, Parsed):
        return zf
    names = set(zf.namelist())
    if "xl/workbook.xml" not in names:
        return Parsed(False, "xlsx", "not an xlsx workbook: no xl/workbook.xml")
    try:
        sheets = [e.get("name", "?") for e in _xml(zf, "xl/workbook.xml").iter() if _local(e.tag) == "sheet"]
        warnings, unsaved = [], 0
        for name in sorted(n for n in names if n.startswith("xl/worksheets/") and n.endswith(".xml")):
            cells = [e for e in _xml(zf, name).iter() if _local(e.tag) == "c"]
            errors = sum(1 for e in cells if e.get("t") == "e")
            if errors:
                warnings.append(f"error values (#DIV/0!, #REF! and the like) in {errors} cells of {name}")
            for e in cells:
                parts = {_local(x.tag): x for x in e}
                saved = parts.get("v")
                unsaved += "f" in parts and (saved is None or not (saved.text or "").strip())
        if unsaved:
            warnings.append(
                f"{unsaved} cells hold formulas with no saved value; programs that read values see them empty:"
                " recalculate (for example with LibreOffice) or write the values"
            )
        text = ""
        if "xl/sharedStrings.xml" in names:
            text = "\n".join(e.text or "" for e in _xml(zf, "xl/sharedStrings.xml").iter() if _local(e.tag) == "t")
    except (ElementTree.ParseError, UnsafeXml, zipfile.BadZipFile, KeyError) as exc:
        return Parsed(False, "xlsx", f"xlsx: unreadable part: {exc}")
    if not sheets:
        return Parsed(False, "xlsx", "xlsx: the workbook lists no sheets")
    return _with_placeholders("xlsx", "xlsx: sheets " + ", ".join(sheets), text, warnings)


def _docx(data: bytes) -> Parsed:
    zf = _open_zip("docx", data)
    if isinstance(zf, Parsed):
        return zf
    if "word/document.xml" not in zf.namelist():
        return Parsed(False, "docx", "not a docx document: no word/document.xml")
    try:
        root = _xml(zf, "word/document.xml")
    except (ElementTree.ParseError, UnsafeXml, zipfile.BadZipFile) as exc:
        return Parsed(False, "docx", f"docx: unreadable document.xml: {exc}")
    paragraphs = sum(1 for e in root.iter() if _local(e.tag) == "p")
    text = "\n".join(e.text or "" for e in root.iter() if _local(e.tag) == "t")
    return _with_placeholders("docx", f"docx: {paragraphs} paragraphs", text)


def _zip(data: bytes) -> Parsed:
    zf = _open_zip("zip", data)
    if isinstance(zf, Parsed):
        return zf
    try:
        bad = zf.testzip()
    except (zipfile.BadZipFile, OSError, EOFError) as exc:
        return Parsed(False, "zip", f"zip: corrupt: {exc}")
    if bad is not None:
        return Parsed(False, "zip", f"zip: member {bad} is corrupt")
    infos = [i for i in zf.infolist() if not i.is_dir()]
    members = tuple(i.filename for i in infos)
    if not members:
        return Parsed(False, "zip", "zip: no files inside")
    warnings, failures, broken = [], [], []
    tops = {m.split("/", 1)[0] for m in members}
    if len(tops) == 1 and all("/" in m for m in members):
        warnings.append(f"all members are inside one folder '{tops.pop()}/'; graders may expect them at the top level")
    for name in members:
        if name.startswith("/") or ".." in PurePosixPath(name).parts:
            warnings.append(f"{name}: unsafe member name (absolute or with ..)")
    for info in infos:
        fmt = format_of(info.filename)
        if fmt is None or fmt == "zip":
            continue  # unknown formats are not checked, and nested archives are not opened
        if info.file_size > MAX_MEMBER_PARSE_BYTES:
            warnings.append(f"{info.filename}: not read back: {info.file_size} bytes")
            continue
        parsed = parse_bytes(fmt, zf.read(info), info.filename)
        if not parsed.ok:
            failures.append(f"member {info.filename}: {parsed.summary}")
            if parsed.judged:
                broken.append(info.filename)
        warnings.extend(f"{info.filename}: {w}" for w in parsed.warnings)
    summary = f"zip: {len(members)} members"
    if failures:
        told = summary + "; " + "; ".join(failures)
        return Parsed(False, "zip", told, tuple(warnings), members, judged=bool(broken), broken=tuple(broken))
    return Parsed(True, "zip", summary, tuple(warnings), members)


def _empty(label: str, name: str) -> Parsed:
    if os.path.basename(name) == "__init__.py":  # it marks a package and need not hold anything
        return Parsed(True, label, "python: 0 lines")
    return Parsed(False, label, "empty file")


def parse_bytes(fmt: str | None, data: bytes, name: str = "", *, content: bool = False) -> Parsed:
    """Checks that `data` is a well-formed `fmt` file and summarizes its shape; with `content`, a file that
    parses also carries its tables, keys and text."""
    parsed = _parse_bytes(fmt, data, name)
    if content and parsed.ok:
        parsed = dataclasses.replace(parsed, content=content_of(fmt, data, name))
    return parsed


def _parse_bytes(fmt: str | None, data: bytes, name: str = "") -> Parsed:
    label = fmt or "unknown"
    if not data:
        return _empty(label, name)
    if fmt is None:
        return Parsed(True, "unknown", f"unchecked: {len(data)} bytes")
    parsers = {
        "zip": _zip,
        "xlsx": _xlsx,
        "docx": _docx,
        "pdf": _pdf,
        "csv": _csv,
        "json": _json,
        "text": _text,
        "ifc": _ifc,
        "dxf": _dxf,
    }
    if fmt == "python":
        return _python(data, name)
    if fmt not in parsers:
        return Parsed(True, label, f"unchecked: {len(data)} bytes")
    return parsers[fmt](data)


def parse_file(path: str, fmt: str | None, content: bool = False) -> dict:
    """Worker entry point: parses the file at `path` (on the harness side) and returns the result as a dict."""
    with open(path, "rb") as f:
        data = f.read()
    return dataclasses.asdict(parse_bytes(fmt, data, os.path.basename(path), content=content))


def _from_dict(value: dict) -> Parsed:
    return Parsed(
        bool(value["ok"]),
        str(value["format"]),
        str(value["summary"]),
        tuple(value.get("warnings") or ()),
        tuple(value.get("members") or ()),
        content_from_dict(value["content"]) if value.get("content") else None,
        bool(value.get("judged", True)),
        tuple(value.get("broken") or ()),
    )


async def parse_in_worker(
    workers, data: bytes, fmt: str | None, *, timeout_sec: float = 60, content: bool = False
) -> Parsed:
    """Parses `data` in a worker; a worker that fails or is killed gives a failed parse, never an exception."""
    path = None
    try:
        fd, path = tempfile.mkstemp(prefix="ple-parse-")
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        args = {"path": path, "fmt": fmt, "content": content}
        result = await workers.call("ple.roundtrip:parse_file", args, timeout_sec=timeout_sec)
    except OSError as exc:
        return Parsed(False, fmt or "unknown", f"could not be parsed: {type(exc).__name__}: {exc}", judged=False)
    finally:
        if path is not None:
            with contextlib.suppress(OSError):
                os.unlink(path)
    if not result.ok:
        return Parsed(False, fmt or "unknown", f"could not be parsed: {result.error}", judged=False)
    return _from_dict(result.value)


async def check_issued(c: Container, path: str, workers, *, timeout_sec: float = 60, content: bool = False) -> Parsed:
    """Reads the deliverable at `path` back from the container and parses it; with `content`, also its tables,
    keys and text."""
    fmt = format_of(path)
    label = fmt or "unknown"
    info = await probe(c, path)
    if info.kind != "file":
        reason = {"missing": "missing", "dir": "a directory", "link": "a symlink"}.get(info.kind, "not a regular file")
        return Parsed(False, label, reason, judged=info.kind != "link")
    if info.size == 0:
        return _empty(label, path)
    if info.size > MAX_READ_BYTES:
        return Parsed(True, label, f"not read back: {info.size} bytes", (f"{path} is too large to read back",))
    try:
        data = await c.read_file(path)
    except Exception as exc:  # noqa: BLE001 - an unreadable file is a failed check
        return Parsed(False, label, f"unreadable: {exc}", judged=False)
    return await parse_in_worker(workers, data, fmt, timeout_sec=timeout_sec, content=content)
