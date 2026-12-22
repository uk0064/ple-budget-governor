"""Values that two deliverables state differently.

A named value is a JSON scalar, keyed by its last key with the object that holds it (`feeder` and `length_m`
make `feeder length`; a container such as `results` adds nothing), or a cell of a table with exactly one data
row, keyed by its header. Two names match whatever their case, their separators and the unit at their end; two
amounts are put in one unit first and held to the precision of the less precise one. Generic names (total,
count, id), names of one word (`length`, `limit`: which object they belong to is not known), and names only
one file holds are never compared, and a file is never compared with itself.
"""

from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation

from ple.readback import Content
from ple.requirements import unit_from_header
from ple.units import same_as_shown

MAX_LINES = 5
MAX_NAMES_PER_FILE = 2_000
GENERIC = frozenset(
    (
        "id", "name", "count", "total", "value", "qty", "quantity", "number", "no", "item", "type", "status",
        "result", "units", "unit", "notes", "note", "description", "page", "rev", "revision", "date", "index",
        "row", "version", "score", "level", "code", "tag", "label",
    )
)  # fmt: skip
# objects that hold results without naming what they are about
CONTAINERS = frozenset(
    (
        "result", "results", "summary", "output", "outputs", "data", "values", "input", "inputs", "calc", "calcs",
        "calculation", "calculations", "design", "report", "answer", "answers", "totals", "checks", "parameters",
        "params", "properties", "metrics", "details",
    )
)  # fmt: skip
RELATIVE = 1e-9


def fold(raw: str) -> str:
    """A name without its trailing unit, in lower case, with `_`, `-` and spaces folded to one space."""
    name = str(raw).strip()
    if unit_from_header(name):
        name = re.sub(r"(\([^()]*\)|\[[^\[\]]*\]|,[^,]*|[_\s][^_\s]+)\s*$", "", name)
    return " ".join(re.split(r"[_\-\s]+", name.casefold())).strip()


def _number(value) -> str | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, int | float):
        return repr(value)
    text = str(value).strip().replace(",", "")
    try:
        Decimal(text)
    except InvalidOperation:
        return None
    return text if re.fullmatch(r"[-+]?(\d+\.?\d*|\.\d+)([eE][-+]?\d+)?", text) else None


def _scalars(value, found: dict[str, list[tuple[str, str]]], depth: int = 0, holder: str = "") -> None:
    """The numbers in a JSON object, by name: the key, after the key of the object that holds it unless that
    object is a container."""
    if depth > 20 or not isinstance(value, dict):
        return
    for key, item in value.items():
        if isinstance(item, dict):
            _scalars(item, found, depth + 1, "" if fold(key) in CONTAINERS else fold(key))
        elif (shown := _number(item)) is not None:
            name = f"{holder} {fold(key)}".strip()
            found.setdefault(name, []).append((str(key), shown))


def named_values(path: str, content: Content) -> dict[str, tuple[str, str, str]]:
    """Folded name -> (the name as written, the number as written, the unit the name states). A name the file
    gives two different numbers is left out: which one the other file should match is not known."""
    raw: dict[str, list[tuple[str, str]]] = {}
    for _, value in content.json:
        _scalars(value, raw)
    for table in content.tables:
        if len(table.grid) != 2:
            continue
        for header, cell in zip(table.grid[0], table.grid[1]):
            if (shown := _number(cell)) is not None and str(header).strip():
                raw.setdefault(str(header), []).append((str(header), shown))
    named: dict[str, tuple[str, str, str]] = {}
    clash: set[str] = set()
    for key, items in list(raw.items())[:MAX_NAMES_PER_FILE]:
        name = fold(key)
        if len(name) < 4 or name in GENERIC or " " not in name:
            continue
        for written, shown in items:
            entry = (written, shown, unit_from_header(written) or "")
            if name in named and named[name][1] != shown:
                clash.add(name)
            named.setdefault(name, entry)
    return {k: v for k, v in named.items() if k not in clash}


def _differ(a: tuple[str, str, str], b: tuple[str, str, str]) -> bool:
    """Whether two written amounts (name, number, unit) differ by more than the coarser one's precision; False
    when they cannot be compared."""
    return same_as_shown(a[1:], b[1:], RELATIVE) is False


def disagreements(contents: dict[str, Content]) -> list[str]:
    """One line per name that two deliverables give different amounts, at most MAX_LINES."""
    seen: dict[str, list[tuple[str, tuple[str, str, str]]]] = {}
    for path in sorted(contents):
        for name, entry in named_values(path, contents[path]).items():
            seen.setdefault(name, []).append((path, entry))
    lines = []
    for name in sorted(seen):
        items = seen[name]
        first_path, first = items[0]
        for path, entry in items[1:]:
            if path != first_path and _differ(first, entry):
                lines.append(
                    f"{first_path} `{first[0]}` = {first[1]} but {path} `{entry[0]}` = {entry[1]}; one of them is stale"
                )
                break
        if len(lines) >= MAX_LINES:
            break
    return lines
