"""The task's own list of asks, and the column, sheet and key names it requires, read from the instruction.

Items are the instruction's numbered and bulleted points; an instruction with few of them also contributes its
sentences that state a hard limit (must, at most, exactly, ...). Sections that describe what the task provides
(situation, inputs, what you are given) give no items, and neither does a point that only describes a provided
file. Names are backticked identifiers that sit right next to the word column, field, key or sheet, follow a
lead-in line such as "with these columns:", form a comma-separated header list, or fill a markdown schema
table. The checklist is shown to the model once, before it finishes, so it can check its deliverables against
the task's own words.
"""

import posixpath
import re
from collections.abc import Iterable
from dataclasses import dataclass

MAX_ITEMS = 25
MAX_ITEM_CHARS = 220
MIN_LIST_ITEMS = 3
MAX_NAME_CHARS = 60

COVERAGE_HEAD = (
    "Before you finish, check the deliverables against the task's own list. Make sure each item below is "
    "answered in a deliverable, fix what is missing, then give your final summary:"
)

_LIST = re.compile(r"^(?P<indent>\s*)(?:\d{1,3}[.)]|\([A-Za-z0-9]{1,3}\)|[A-Za-z][.)]|[-*•])\s+(?P<text>\S.*)$")
_HEADING = re.compile(r"^\s*(?P<marks>#{1,6})\s+(?P<text>.*)$")
_FENCE = re.compile(r"^\s*(```|~~~)")
_TABLE = re.compile(r"^\s*\|")
_RULE = re.compile(r"^\s*\|?\s*:?-{2,}")
_SENTENCE_END = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9`\"(\[])")
_MODAL = re.compile(
    r"\b(must|exactly|at least|at most|no more than|not exceed|within|required|do not)\b", re.IGNORECASE
)
# Sections that describe what the task provides rather than what it asks for, unless the heading also names asks.
_INPUT_HEADING = re.compile(
    r"\b(situation|inputs?|given|background|context|provided|verifier|diagnostic|resources|references?)\b",
    re.IGNORECASE,
)
_ASK_HEADING = re.compile(
    r"\b(deliverables?|outputs?|submit|submission|produce|report|requirements?|return|write)\b", re.IGNORECASE
)
_WORD = r"(columns?|headers?|fields?|keys?|sheets?|tabs?)"
_BEFORE = re.compile(rf"\b{_WORD}(?:\s+(?:named|called|titled|headed|labell?ed))?\s*[:—–-]?\s*$", re.IGNORECASE)
_AFTER = re.compile(rf"^\s*{_WORD}\b", re.IGNORECASE)
_LEAD = re.compile(r"\b(columns|headers|fields|keys)\b[^.:]{0,20}:$", re.IGNORECASE)
_TICKED = re.compile(r"`([^`\n]+)`")
_RUN = re.compile(r"`[^`\n]+`(?:\s*(?:,|·|/|&)?\s*(?:(?:and|or)\s+)?`[^`\n]+`)*")
_IDENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_EXTENSION = re.compile(r"\.[A-Za-z][A-Za-z0-9]{0,4}$")
_PATHLIKE = re.compile(r"(?:^|[\s(`])(/?(?:[\w.~-]+/)*[\w.-]+\.[A-Za-z][A-Za-z0-9]{0,4})(?=$|[\s),;:`])")
_TABLE_HEADS = {"column", "columns", "column name", "field", "fields", "field name", "key", "keys", "name"}


@dataclass(frozen=True)
class Item:
    id: str
    text: str


@dataclass(frozen=True)
class Name:
    name: str
    kind: str  # "column", "sheet" or "key"
    file: str | None  # the deliverable it belongs to, when the instruction says


@dataclass(frozen=True)
class Checklist:
    items: tuple[Item, ...] = ()
    names: tuple[Name, ...] = ()
    more: int = 0


@dataclass
class _Unit:
    text: str
    kind: str  # "item", "prose", "table" or "heading"
    table: list[list[str]] | None = None
    level: int = 0  # heading level


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def _cells(line: str) -> list[str]:
    return [c.strip() for c in line.strip().strip("|").split("|")]


def _units(instruction: str) -> list[_Unit]:
    """The instruction as headings, list items, prose sentences and tables, in order."""
    units: list[_Unit] = []
    prose: list[str] = []
    item: list[str] | None = None
    table: list[list[str]] | None = None
    fenced = False

    def flush_prose():
        if prose:
            for sentence in _SENTENCE_END.split(_clean(" ".join(prose))):
                if sentence:
                    units.append(_Unit(sentence, "prose"))
            prose.clear()

    def flush_item():
        nonlocal item
        if item is not None:
            units.append(_Unit(_clean(" ".join(item)), "item"))
            item = None

    def flush_table():
        nonlocal table
        if table:
            units.append(_Unit("", "table", table))
        table = None

    def flush():
        flush_prose()
        flush_item()
        flush_table()

    for line in instruction.splitlines():
        if _FENCE.match(line):
            flush()
            fenced = not fenced
            continue
        if fenced:
            continue
        if _TABLE.match(line):
            flush_prose()
            flush_item()
            if table is None:
                table = []
            if not _RULE.match(line):
                table.append(_cells(line))
            continue
        flush_table()
        if heading := _HEADING.match(line):
            flush()
            units.append(_Unit(_clean(heading.group("text")), "heading", level=len(heading.group("marks"))))
            continue
        if not line.strip():
            flush()
            continue
        if m := _LIST.match(line):
            flush_prose()
            flush_item()
            item = [m.group("text")]
            continue
        if item is not None and (line[:1].isspace() or line.lstrip()[:1].islower()):
            item.append(line.strip())
            continue
        flush_item()
        prose.append(line.strip())
    flush()
    return units


def _base(path: str) -> str:
    """The file name of a deliverable path, or of the member in a `archive.zip:member` path."""
    if ".zip:" in path:
        path = path.split(".zip:", 1)[1]
    return posixpath.basename(path.rstrip("/")).lower()


def _deliverable_mentions(text: str, deliverables: list[str]) -> list[tuple[int, str]]:
    """(position, deliverable path) for each mention in `text` of a deliverable, matched by file name."""
    by_base: dict[str, list[str]] = {}
    for d in deliverables:
        by_base.setdefault(_base(d), []).append(d)
    found = []
    for m in _PATHLIKE.finditer(text):
        hits = by_base.get(posixpath.basename(m.group(1)).lower(), [])
        if len(hits) == 1:
            found.append((m.start(1), hits[0]))
    return found


@dataclass
class _Section:
    """Where the reading is: inside a section that describes inputs, and the deliverable a heading names."""

    skip_level: int | None = None
    file: str | None = None
    file_level: int | None = None

    def enter(self, heading: _Unit, deliverables: list[str]) -> None:
        if self.skip_level is None or heading.level <= self.skip_level:
            inputs = _INPUT_HEADING.search(heading.text) and not _ASK_HEADING.search(heading.text)
            self.skip_level = heading.level if inputs else None
        if self.file_level is not None and heading.level <= self.file_level:
            self.file, self.file_level = None, None
        if mentions := _deliverable_mentions(heading.text, deliverables):
            self.file, self.file_level = mentions[0][1], heading.level

    @property
    def skipped(self) -> bool:
        return self.skip_level is not None


def _is_listing(text: str, deliverables: list[str]) -> bool:
    """A list item that only describes a file or folder the task provides."""
    first = _TICKED.match(text.lstrip("*_ "))
    if not first:
        return False
    token = first.group(1).strip()
    if "/" not in token and not _EXTENSION.search(token):
        return False
    return posixpath.basename(token.rstrip("/")).lower() not in {_base(d) for d in deliverables}


def _items(units: list[_Unit], deliverables: list[str]) -> tuple[list[str], int]:
    section = _Section()
    listed, modal = [], []
    for u in units:
        if u.kind == "heading":
            section.enter(u, deliverables)
        elif section.skipped:
            continue
        elif u.kind == "item" and not _is_listing(u.text, deliverables):
            listed.append(u)
        elif u.kind == "prose" and _MODAL.search(u.text):
            modal.append(u)
    chosen = [u for u in units if u in listed or (len(listed) < MIN_LIST_ITEMS and u in modal)]
    texts, seen = [], set()
    for u in chosen:
        key = u.text.lower()
        if key in seen:
            continue
        seen.add(key)
        texts.append(u.text if len(u.text) <= MAX_ITEM_CHARS else u.text[: MAX_ITEM_CHARS - 1] + "…")
    return texts[:MAX_ITEMS], max(len(texts) - MAX_ITEMS, 0)


def _nearest(position: int, marks: list[tuple[int, str]]) -> str | None:
    """The mark that most closely precedes `position`, else the first one after it."""
    before = [v for p, v in marks if p < position]
    if before:
        return before[-1]
    after = [v for p, v in marks if p > position]
    return after[0] if after else None


def _kind(word: str | None, file: str | None) -> str:
    word = (word or "").lower()
    if word.startswith(("sheet", "tab")):
        return "sheet"
    if word.startswith("key") or (file or "").lower().endswith(".json"):
        return "key"
    return "column"


def _is_name(token: str) -> bool:
    return (
        0 < len(token) <= MAX_NAME_CHARS
        and re.search(r"[A-Za-z]", token) is not None
        and not re.search(r"[/<>{}=$]", token)
        and not _EXTENSION.search(token)
    )


def _parts(token: str) -> list[str]:
    """The names a backticked token holds: one, or each of a comma-separated header list."""
    token = token.strip()
    if "," not in token:
        return [token] if _is_name(token) else []
    parts = [p.strip() for p in token.split(",")]
    return parts if all(_IDENT.fullmatch(p) for p in parts) else []


def _names_in(text: str, deliverables: list[str], lead: tuple[str, str | None] | None, default: str | None):
    text = text.replace("**", "").replace("__", "")
    files = _deliverable_mentions(text, deliverables)
    found = []
    for run in _RUN.finditer(text):
        file = _nearest(run.start(), files) or default
        word = None
        if (m := _BEFORE.search(text[max(0, run.start() - 40) : run.start()])) or (
            m := _AFTER.match(text[run.end() :])
        ):
            word = m.group(1)
        elif lead is not None and run.start() == 0:
            word, file = lead[0], _nearest(run.start(), files) or lead[1] or default
        for token in _TICKED.findall(run.group(0)):
            parts = _parts(token)
            if word is None and len(parts) < 3:
                continue  # without the word, only a comma-separated header list counts
            found += [Name(p, _kind(word, file), file) for p in parts]
    return found


def _table_names(table: list[list[str]], file: str | None) -> list[Name]:
    if len(table) < 2 or not table[0]:
        return []
    head = table[0][0].strip("`*_ ").lower()
    if head not in _TABLE_HEADS:
        return []
    found = []
    for row in table[1:]:
        cell = row[0].strip() if row else ""
        ticked = _TICKED.search(cell)
        token = ticked.group(1).strip() if ticked else cell.strip("*_ ")
        if (ticked and _is_name(token)) or _IDENT.fullmatch(token or "-"):
            found.append(Name(token, _kind(head, file), file))
    return found


def _names(units: list[_Unit], deliverables: list[str]) -> list[Name]:
    found: list[Name] = []
    section = _Section()
    lead: tuple[str, str | None] | None = None
    last_file: str | None = None
    for u in units:
        if u.kind == "heading":
            section.enter(u, deliverables)
            lead, last_file = None, section.file
            continue
        if section.skipped:
            lead = None
            continue
        if u.kind == "table":
            found += _table_names(u.table or [], last_file or section.file)
            continue
        mentions = _deliverable_mentions(u.text, deliverables)
        found += _names_in(u.text, deliverables, lead if u.kind == "item" else None, section.file)
        if mentions:
            last_file = mentions[-1][1]
        if m := _LEAD.search(u.text):
            lead = (m.group(1), mentions[-1][1] if mentions else section.file)
        elif u.kind == "prose" or u.text.endswith(":"):
            lead = None
    return list(dict.fromkeys(found))


def extract(instruction: str, deliverables: Iterable[str] = ()) -> Checklist:
    """The task's checklist: its own items, in order, and the names it requires of the deliverables."""
    units = _units(instruction)
    deliverables = list(deliverables)
    texts, more = _items(units, deliverables)
    items = tuple(Item(f"C{n}", text) for n, text in enumerate(texts, 1))
    return Checklist(items, tuple(_names(units, deliverables)), more)


def coverage_note(checklist: Checklist) -> str:
    """The pre-finish coverage pass; empty when the task lists fewer than two items."""
    if len(checklist.items) < 2:
        return ""
    lines = [COVERAGE_HEAD, *(f"{i.id}. {i.text}" for i in checklist.items)]
    if checklist.more:
        lines.append(f"(and {checklist.more} more items in the task)")
    return "\n".join(lines)
