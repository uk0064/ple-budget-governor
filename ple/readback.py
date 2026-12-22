"""The content of issued files, read back as tables, JSON values and text, and the values at a bound location.

A bound location is written `path[:member]#selector`: `path` is the deliverable (relative to the workdir or
absolute), `:member` names a file inside a zip, and the selector is a column (`flow_gpm`, or `Sheet:flow_gpm`),
one cell (`Sheet!B7`) or a JSON key path (`pumps.flow`, where lists apply to every element). Parsing is pure
standard library and runs inside a worker; content past the size limits is cut, never an error.
"""

import csv
import io
import json
import posixpath
import re
import zipfile
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import PurePosixPath
from xml.etree import ElementTree

MAX_TEXT_CHARS = 200_000
MAX_ROWS = 5_000
MAX_COLS = 200
MAX_MEMBER_BYTES = 50_000_000
MAX_TOTAL_CELLS = 1_000_000  # across every table of one file, zip members included
MAX_JSON_CHARS = 5_000_000  # JSON text whose parsed values are kept, across one file
MAX_KEYS = 5_000
MAX_SHEETS = 50
HEADER_SEARCH_ROWS = 20

_TABLE_FORMATS = {".csv": "csv", ".xlsx": "xlsx", ".xlsm": "xlsx", ".json": "json", ".docx": "docx"}
_TEXT_SUFFIXES = {".md", ".txt"}


class UnsafeXml(ValueError):
    """An XML part that is not parsed: it declares a DTD or entities, which Office files never do, or it is too
    large to hold in memory once unpacked."""


def safe_xml(zf: zipfile.ZipFile, name: str) -> ElementTree.Element:
    # Refuse a part by its unpacked size before reading it: a few kilobytes on disk can unpack to gigabytes.
    size = zf.getinfo(name).file_size
    if size > MAX_MEMBER_BYTES:
        raise UnsafeXml(f"{name} unpacks to {size} bytes (more than {MAX_MEMBER_BYTES})")
    data = zf.read(name)
    # Refuse DTDs before parsing: no entity expansion or external entity can reach the parser.
    if re.search(rb"<!(?:DOCTYPE|ENTITY)", data, re.IGNORECASE):
        raise UnsafeXml(f"{name} declares a DTD")
    return ElementTree.fromstring(data)


def local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


@dataclass(frozen=True)
class Table:
    name: str  # "" for a CSV file, the sheet for a workbook; zip members prefix it with "member:" or are it
    grid: tuple[tuple[str, ...], ...]


@dataclass(frozen=True)
class Content:
    text: str = ""
    tables: tuple[Table, ...] = ()
    keys: tuple[str, ...] = ()  # JSON key paths, without list indexes
    sheets: tuple[str, ...] = ()
    json: tuple[tuple[str, object], ...] = ()  # (zip member or "", parsed JSON value)


@dataclass
class _Budget:
    """What one file's content may still hold; zip members share their archive's budget."""

    cells: int
    json_chars: int
    text_chars: int = MAX_TEXT_CHARS

    def fit(self, grid: tuple[tuple[str, ...], ...]) -> tuple[tuple[str, ...], ...]:
        width = max((len(r) for r in grid), default=0)
        keep = min(len(grid), self.cells // max(width, 1))
        self.cells -= keep * width
        return grid[:keep]


def content_from_dict(value: dict) -> Content:
    return Content(
        str(value.get("text") or ""),
        tuple(Table(str(t["name"]), tuple(tuple(row) for row in t["grid"])) for t in value.get("tables") or ()),
        tuple(value.get("keys") or ()),
        tuple(value.get("sheets") or ()),
        tuple((str(m), v) for m, v in value.get("json") or ()),
    )


def _cap(text: str) -> str:
    return text[:MAX_TEXT_CHARS]


def _decode(data: bytes) -> str:
    return data.decode("utf-8-sig", "replace")


def _rect(rows: list[list[str]]) -> tuple[tuple[str, ...], ...]:
    rows = [r[:MAX_COLS] for r in rows[:MAX_ROWS]]
    width = max((len(r) for r in rows), default=0)
    return tuple(tuple(r + [""] * (width - len(r))) for r in rows)


def _csv(data: bytes, budget: _Budget) -> Content:
    text = _decode(data)
    rows = []
    for row in csv.reader(io.StringIO(text)):
        rows.append(row)
        if len(rows) >= MAX_ROWS:
            break
    return Content(_cap(text), (Table("", budget.fit(_rect(rows))),))


def _col(ref: str) -> int:
    n = 0
    for ch in ref:
        n = n * 26 + ord(ch.upper()) - 64
    return n - 1


_REF = re.compile(r"^([A-Za-z]{1,3})(\d+)$")


def _sheet_paths(zf: zipfile.ZipFile) -> list[tuple[str, str]]:
    """(sheet name, part name) in workbook order, through the workbook's relationships."""
    names = set(zf.namelist())
    rels = {}
    if "xl/_rels/workbook.xml.rels" in names:
        for e in safe_xml(zf, "xl/_rels/workbook.xml.rels").iter():
            if local(e.tag) == "Relationship":
                target = e.get("Target", "")
                part = target.lstrip("/") if target.startswith("/") else posixpath.normpath(f"xl/{target}")
                rels[e.get("Id")] = part
    out = []
    for i, e in enumerate((e for e in safe_xml(zf, "xl/workbook.xml").iter() if local(e.tag) == "sheet"), 1):
        rid = next((v for k, v in e.attrib.items() if local(k) == "id"), None)
        part = rels.get(rid) or f"xl/worksheets/sheet{i}.xml"
        if part in names:
            out.append((e.get("name", f"Sheet{i}"), part))
    return out


def _cell_text(c: ElementTree.Element, shared: list[str]) -> tuple[str, bool]:
    """A cell's value as text, and whether it is a formula with no saved value."""
    kind = c.get("t", "n")
    v = next((x for x in c if local(x.tag) == "v"), None)
    has_formula = any(local(x.tag) == "f" for x in c)
    if kind == "inlineStr":
        return "".join(t.text or "" for t in c.iter() if local(t.tag) == "t"), False
    if v is None or v.text is None:
        return "", has_formula
    if kind == "s":
        try:
            return shared[int(v.text)], False
        except (ValueError, IndexError):
            return "", False
    return v.text, False


def xlsx_sheets(zf: zipfile.ZipFile, budget: _Budget) -> tuple[list[Table], int]:
    """The workbook's sheets as tables (the first MAX_SHEETS, within the budget), and how many formula cells
    have no saved value."""
    shared = []
    if "xl/sharedStrings.xml" in zf.namelist():
        for si in safe_xml(zf, "xl/sharedStrings.xml"):
            if local(si.tag) == "si":
                shared.append("".join(t.text or "" for t in si.iter() if local(t.tag) == "t"))
    tables, unsaved = [], 0
    for name, part in _sheet_paths(zf)[:MAX_SHEETS]:
        cells: dict[tuple[int, int], str] = {}
        next_row = 0
        for row in safe_xml(zf, part).iter():
            if local(row.tag) != "row":
                continue
            r = int(row.get("r", next_row + 1)) - 1
            next_row = r + 1
            col = 0
            for c in row:
                if local(c.tag) != "c":
                    continue
                if m := _REF.match(c.get("r", "")):
                    col = _col(m.group(1))
                text, missing = _cell_text(c, shared)
                unsaved += missing
                if r < MAX_ROWS and col < MAX_COLS and text != "":
                    cells[(r, col)] = text
                col += 1
        width = max((c for _, c in cells), default=-1) + 1
        height = min(max((r for r, _ in cells), default=-1) + 1, budget.cells // max(width, 1))
        budget.cells -= height * width
        grid = tuple(tuple(cells.get((r, c), "") for c in range(width)) for r in range(height))
        tables.append(Table(name, grid))
    return tables, unsaved


def _xlsx(data: bytes, budget: _Budget) -> Content:
    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        tables, _ = xlsx_sheets(zf, budget)
    text = "\n".join(cell for t in tables for row in t.grid for cell in row if cell)
    return Content(_cap(text), tuple(tables), sheets=tuple(t.name for t in tables))


def _key_paths(value: object, prefix: str = "") -> list[str]:
    out = []
    if isinstance(value, dict):
        for k, v in value.items():
            path = f"{prefix}.{k}" if prefix else str(k)
            out.append(path)
            out += _key_paths(v, path)
    elif isinstance(value, list):
        for item in value[:MAX_ROWS]:
            out += _key_paths(item, prefix)
    return out


def _json(data: bytes, budget: _Budget) -> Content:
    text = _decode(data)
    if len(text) > budget.json_chars:
        return Content(_cap(text))
    budget.json_chars -= len(text)
    value = json.loads(text)
    keys = tuple(dict.fromkeys(_key_paths(value)))[:MAX_KEYS]
    return Content(_cap(text), keys=keys, json=(("", value),))


def _word_parts(node, *kinds: str):
    """The elements of `kinds` under `node`, in order, none inside another."""
    for child in node:
        if local(child.tag) in kinds:
            yield child
        else:
            yield from _word_parts(child, *kinds)


def _word_text(paragraph) -> str:
    return "".join(t.text or "" for t in paragraph.iter() if local(t.tag) == "t")


def _docx(data: bytes, budget: _Budget) -> Content:
    """The document's text: a paragraph to a line, and a table row to a line with bars between its cells."""
    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        root = safe_xml(zf, "word/document.xml")
    lines = []
    for part in _word_parts(root, "p", "tbl"):
        if local(part.tag) == "p":
            lines.append(_word_text(part))
            continue
        for row in _word_parts(part, "tr"):
            cells = [" ".join(filter(None, map(_word_text, _word_parts(c, "p")))) for c in _word_parts(row, "tc")]
            if any(cells):
                lines.append(" | ".join(cells))
    return Content(_cap("\n".join(lines)))


def _zip(data: bytes, budget: _Budget) -> Content:
    texts, tables, keys, sheets, values = [], [], [], [], []
    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        for info in zf.infolist():
            suffix = PurePosixPath(info.filename).suffix.lower()
            fmt = _TABLE_FORMATS.get(suffix) or ("text" if suffix in _TEXT_SUFFIXES else None)
            if info.is_dir() or fmt is None or info.file_size > MAX_MEMBER_BYTES:
                continue
            if fmt != "text" and budget.cells <= 0 and budget.json_chars <= 0 and budget.text_chars <= 0:
                continue
            member = content_of(fmt, zf.read(info), info.filename, budget)
            name = info.filename
            texts.append(member.text[: max(budget.text_chars, 0)])
            budget.text_chars -= len(member.text)
            for t in member.tables:
                tables.append(Table(f"{name}:{t.name}" if t.name else name, t.grid))
            keys += member.keys
            sheets += [f"{name}:{s}" for s in member.sheets]
            values += [(name, v) for _, v in member.json]
    keys = list(dict.fromkeys(keys))[:MAX_KEYS]
    return Content(_cap("\n".join(texts)), tuple(tables), tuple(keys), tuple(sheets), tuple(values))


_READERS = {"csv": _csv, "xlsx": _xlsx, "json": _json, "docx": _docx, "zip": _zip}


def content_of(fmt: str | None, data: bytes, name: str = "", budget: _Budget | None = None) -> Content:
    """What a file holds, as far as checks need it, within the size limits; an unreadable file gives empty
    content."""
    budget = budget or _Budget(MAX_TOTAL_CELLS, MAX_JSON_CHARS)
    try:
        if fmt in _READERS:
            return _READERS[fmt](data, budget)
        if fmt in ("text", "python"):
            return Content(_cap(_decode(data)))
    except (
        ValueError,
        KeyError,
        zipfile.BadZipFile,
        ElementTree.ParseError,
        csv.Error,
        OSError,
        EOFError,
        RecursionError,
    ):
        pass
    return Content()


def parse_where(where: str) -> tuple[str, str, str]:
    """(path as written, zip member, selector) of a bound location."""
    path, _, selector = where.strip().partition("#")
    member = ""
    if ":" in path:
        head, _, tail = path.partition(":")
        if head.lower().endswith(".zip"):
            path, member = head, tail
    return path.strip(), member.strip(), selector.strip()


def split_where(where: str, workdir: str) -> tuple[str, str, str]:
    """(file path, zip member, selector) of a bound location; a relative path is taken from the workdir."""
    path, member, selector = parse_where(where)
    if not path.startswith("/"):
        path = posixpath.join(workdir, path)
    return posixpath.normpath(path), member, selector


def members(content: Content) -> tuple[str, ...]:
    """The names of the zip members whose tables or JSON were read, sorted."""
    tables = {t.name.split(":", 1)[0] for t in content.tables if t.name}
    return tuple(sorted(tables | {m for m, _ in content.json if m}))


def named(names: Iterable[str], raw: str, *, loosely: bool = True) -> list[str]:
    """The names `raw` could mean, by the closest kind of match that finds any: the one equal to it; those it
    is the tail of, or that are its tail; and, when `loosely`, those with its file name."""
    names = list(names)
    if not raw:
        return []
    if raw in names:
        return [raw]
    tails = [n for n in names if n.endswith("/" + raw) or raw.endswith("/" + n)]
    if tails or not loosely:
        return tails
    base = posixpath.basename(raw)
    return [n for n in names if posixpath.basename(n) == base]


def resolve_bound(
    path: str, member: str, raw: str, deliverables: Sequence[tuple[str, tuple[str, ...]]]
) -> tuple[str, str]:
    """The deliverable and zip member that a loosely written bound location means.

    `path` and `member` are what `split_where` gave, `raw` is the path as written and `deliverables` are
    (path, declared zip members). A path written from another folder goes to the one deliverable it is the
    tail of; a bare file name goes to the one zip that declares it. Anything exact, unknown or ambiguous is
    returned unchanged.
    """
    paths = [p for p, _ in deliverables]
    raw = posixpath.normpath(raw) if raw else ""
    if path in paths or not raw:
        return path, member
    tails = [p for p in paths if p == raw or p.endswith("/" + raw)]
    if tails:
        return (tails[0], member) if len(tails) == 1 else (path, member)
    if not member:
        zips = [(p, declared) for p, declared in deliverables if p.lower().endswith(".zip")]
        hits = [(p, m) for p, declared in zips for m in named(declared, raw)]
        if len(hits) == 1:
            return hits[0]
    return path, member


def _norm(text: str) -> str:
    return re.sub(r"[\s_]+", "", text.lower())


def _match(name: str, options: list[str]) -> str | None:
    if name in options:
        return name
    hits = [o for o in options if _norm(o) == _norm(name)]
    return hits[0] if len(set(hits)) == 1 else None


def _member_tables(content: Content, member: str) -> list[Table]:
    if not member:
        return list(content.tables)
    out = []
    for t in content.tables:
        if t.name == member:
            out.append(Table("", t.grid))
        elif t.name.startswith(member + ":"):
            out.append(Table(t.name[len(member) + 1 :], t.grid))
    return out


def _cell_label(row: int, col: int) -> str:
    letters, n = "", col + 1
    while n:
        n, rem = divmod(n - 1, 26)
        letters = chr(65 + rem) + letters
    return f"{letters}{row + 1}"


def _column(tables: list[Table], name: str) -> tuple[list[tuple[str, str]], str] | None:
    """Values under the first header cell matching `name` (exactly, else one normalized match)."""
    for exact in (True, False):
        for t in tables:
            for r, row in enumerate(t.grid[:HEADER_SEARCH_ROWS]):
                cells = list(row)
                hit = name if exact and name in cells else None if exact else _match(name, cells)
                if hit is None:
                    continue
                col = cells.index(hit)
                values = [(f"row {i + 1}", g[col]) for i, g in enumerate(t.grid) if i > r and g[col].strip()]
                return values, hit
    return None


def _headers(tables: list[Table]) -> list[str]:
    names = []
    for t in tables:
        first = next((row for row in t.grid if any(c.strip() for c in row)), ())
        names += [c for c in first if c.strip()]
    return list(dict.fromkeys(names))


def _walk(value: object, parts: list[str], label: str) -> list[tuple[str, object]] | None:
    if not parts:
        if isinstance(value, list):
            return [(f"{label}[{i}]", item) for i, item in enumerate(value[:MAX_ROWS])]
        return [(label, value)]
    if isinstance(value, list):
        out = []
        for i, item in enumerate(value[:MAX_ROWS]):
            found = _walk(item, parts, f"{label}[{i}]")
            if found:
                out += found
        return out or None
    if isinstance(value, dict):
        key = _match(parts[0], [str(k) for k in value])
        if key is None:
            return None
        return _walk(value[key], parts[1:], f"{label}.{key}" if label else key)
    return None


def _scalar(value: object) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if value is None:
        return ""
    if isinstance(value, (dict, list)):
        return json.dumps(value)
    return str(value)


_TEXT_NUMBER = re.compile(r"(?<![\w.])([-+]?\d+(?:[.,]\d+)*)(?:\s*(%|[A-Za-zµΩ°²³/·]{1,8})(?![A-Za-z]))?")
_NOT_UNITS = frozenset(["and", "for", "the", "of", "to", "at", "on", "or", "is", "with", "from", "by", "per", "as"])


def text_values(text: str, label: str, most: int = MAX_ROWS) -> list[tuple[str, str]]:
    """(the line up to its value, value with its unit) for each line of `text` that holds `label` with a number
    after it."""
    want = label.strip().lower()
    out: list[tuple[str, str]] = []
    for line in text.splitlines():
        at = line.lower().find(want) if want else -1
        if at < 0:
            continue
        end = at + len(want)
        m = _TEXT_NUMBER.search(line, end)
        if m is None:
            continue
        unit = m.group(2) if m.group(2) and m.group(2).lower() not in _NOT_UNITS else ""
        name = re.sub(r"\s+", " ", line[: m.start()]).strip(" :=\t-")
        out.append((name[:80], m.group(1) + (f" {unit}" if unit else "")))
        if len(out) >= most:
            break
    return out


def locate(
    content: Content, selector: str, member: str = "", *, text: bool = False
) -> tuple[list[tuple[str, str]], str]:
    """The (label, raw value) pairs at `selector`, and the header or key path they sit under. With `text`, a
    file that holds only text is read by the lines that hold `selector` with a number after it.

    Raises LookupError naming what the file holds instead when the selector finds nothing.
    """
    if member:
        names = members(content)
        if member not in names:
            raise LookupError(f"has no member {member}; members: {', '.join(names) or 'none'}")
    tables = _member_tables(content, member)
    documents = [v for m, v in content.json if m == member]
    if not selector:
        raise LookupError("names no column, cell or key after #")
    if documents and not tables:
        found = []
        for value in documents:
            found += _walk(value, selector.split("."), "") or []
        if not found:
            keys = [k for k in content.keys if "." not in k] or list(content.keys)
            raise LookupError(f"has no key `{selector}`; keys: {', '.join(keys[:30]) or 'none'}")
        return [(label, _scalar(v)) for label, v in found if _scalar(v).strip()], selector
    if not tables and text and content.text and not documents:
        if found := text_values(content.text, selector):
            return found, selector
        raise LookupError(f"holds no line with `{selector}` and a number after it")
    if not tables:
        raise LookupError("holds no table, sheet or JSON keys")
    sheets = [t.name for t in tables if t.name]
    if "!" in selector:
        sheet, _, ref = selector.rpartition("!")
        m = _REF.match(ref.strip())
        hit = _match(sheet.strip(), sheets)
        if hit is None:
            raise LookupError(f"has no sheet `{sheet}`; sheets: {', '.join(sheets) or 'none'}")
        if not m:
            raise LookupError(f"`{ref}` is not a cell reference such as B7")
        grid = next(t.grid for t in tables if t.name == hit)
        r, c = int(m.group(2)) - 1, _col(m.group(1))
        value = grid[r][c] if r < len(grid) and c < len(grid[r]) else ""
        return [(_cell_label(r, c), value)], ""
    if ":" in selector:
        sheet, _, name = selector.partition(":")
        hit = _match(sheet.strip(), sheets)
        if hit is not None:
            chosen = [t for t in tables if t.name == hit]
            if found := _column(chosen, name.strip()):
                return found
            raise LookupError(f"sheet {hit} has no column `{name.strip()}`; columns: {', '.join(_headers(chosen))}")
    if found := _column(tables, selector):
        return found
    raise LookupError(f"has no column `{selector}`; columns: {', '.join(_headers(tables)) or 'none'}")
