"""Quantity takeoff: counts from the project index's drawing, model and reference data, as a table per file, and
their reconciliation with a schedule column. Pure functions over rows; the project index chooses the files."""

from __future__ import annotations

import csv
import io
import math
from collections import Counter
from dataclasses import dataclass, field

WHATS = ("block", "element", "tag", "length")
TABLE_OF = {"block": "inserts", "element": "elements", "length": "geometry"}
MAX_ROWS = 200  # rows of the count table shown; the total covers every row
MAX_NAMES = 30  # names listed per reconciliation line


@dataclass
class Takeoff:
    """Counted rows (the last cell is the count or the length), the total per name, and notes on what was cut."""

    title: str
    header: list[str]
    rows: list[list[str]] = field(default_factory=list)
    by_name: Counter = field(default_factory=Counter)
    names: dict[str, str] = field(default_factory=dict)  # folded name -> the name as first counted
    notes: list[str] = field(default_factory=list)
    total: float = 0.0
    units: set[str] = field(default_factory=set)

    def add(self, row: list[str], name: str, amount: float) -> None:
        self.rows.append(row)
        self.by_name[fold(name)] += amount
        self.names.setdefault(fold(name), name)
        self.total += amount


def new(what: str) -> Takeoff:
    if what == "block":
        return Takeoff("Blocks inserted in model space, by file, block and layer", ["file", "block", "layer", "count"])
    if what == "element":
        return Takeoff("Model elements, by file, type and storey", ["file", "type", "storey", "count"])
    if what == "tag":
        return Takeoff("Tag mentions, by file and page", ["file", "tag", "page", "count"])
    return Takeoff(
        "Drawn length by file and layer (model space; closed outlines with their area)",
        ["file", "layer", "units", "entities", "length", "closed", "area"],
    )


def fold(text: str) -> str:
    return " ".join(str(text).split()).casefold()


def matches(value: str, pattern: str | None) -> bool:
    """Without a pattern, always; with a trailing `*`, by prefix; otherwise the whole value, without case."""
    if not pattern:
        return True
    pattern = fold(pattern)
    return fold(value).startswith(pattern[:-1]) if pattern.endswith("*") else fold(value) == pattern


def number(value: float) -> str:
    return f"{value:.6g}" if not float(value).is_integer() else str(int(value))


def blocks(t: Takeoff, rel: str, rows: list[list[str]], name: str | None, layer: str | None) -> int:
    """Adds the model-space inserts of one drawing's inserts table; returns the paper-space inserts that match."""
    counts: Counter = Counter()
    paper = 0
    for row in rows[1:]:
        if len(row) < 3 or not matches(row[0], name) or not matches(row[1], layer):
            continue
        if row[2] == "Model":
            counts[(row[0], row[1])] += 1
        else:
            paper += 1
    for (block, lay), n in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0])):
        t.add([rel, block, lay, str(n)], block, n)
    return paper


def elements(t: Takeoff, rel: str, rows: list[list[str]], name: str | None) -> None:
    counts: Counter = Counter()
    for row in rows[1:]:
        if len(row) >= 4 and matches(row[0], name):
            counts[(row[0], row[3])] += 1
    for (kind, storey), n in sorted(counts.items(), key=lambda kv: (kv[0][0], kv[0][1])):
        t.add([rel, kind, storey, str(n)], kind, n)


def lengths(t: Takeoff, rel: str, rows: list[list[str]], layer: str | None, units: str | None) -> None:
    for row in rows[1:]:
        if len(row) < 5 or not matches(row[0], layer):
            continue
        try:
            length = float(row[2])
        except ValueError:
            continue
        t.add([rel, row[0], units or "not set", row[1], row[2], row[3], row[4]], row[0], length)
        t.units.add(units or "not set")


def tags(t: Takeoff, refs: list[tuple[str, str, str, str, int, str]], counted: set[str]) -> None:
    """Adds the mentions per page among `refs` (ident, rel, part, role, n, context) of the files counted."""
    for ident, rel, part, role, n, _ in refs:
        if role == "mentions" and rel in counted:
            t.add([rel, ident, part, str(n)], ident, n)


def table(t: Takeoff) -> list[str]:
    """The title, the header and the rows as CSV, cut at MAX_ROWS, and the total."""
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(t.header)
    writer.writerows(t.rows[:MAX_ROWS])
    lines = [f"{t.title}:", *out.getvalue().splitlines()]
    if len(t.rows) > MAX_ROWS:
        lines.append(f"... and {len(t.rows) - MAX_ROWS} more rows (narrow with name, layer or path)")
    if t.header[-1] == "area":
        if len(t.units) > 1:
            lines.append("total: not added (the drawings' units differ)")
        else:
            lines.append(f"total: {number(t.total)} {next(iter(t.units), '')}".rstrip())
    else:
        lines.append(f"total: {number(t.total)}")
    return lines


def scheduled(rows: list[list[str]], column: str, quantity: str | None) -> tuple[Counter, dict[str, str], list[str]]:
    """Per name in `column`, the rows that hold it or the sum of `quantity`; raises ValueError naming the headers
    when a column is not there."""
    if not rows:
        raise ValueError("the table is empty")
    header = [fold(c) for c in rows[0]]
    shown = ", ".join(str(c) for c in rows[0] if str(c).strip())
    try:
        at = header.index(fold(column))
        qat = header.index(fold(quantity)) if quantity else None
    except ValueError:
        raise ValueError(f"no column {quantity if fold(column) in header else column}; its columns: {shown}") from None
    counts: Counter = Counter()
    names: dict[str, str] = {}
    notes = []
    skipped = 0
    for row in rows[1:]:
        value = str(row[at]).strip() if at < len(row) and row[at] is not None else ""
        if not value:
            continue
        amount = 1.0
        if qat is not None:
            try:
                amount = float(str(row[qat]).replace(",", ""))
            except (IndexError, ValueError):
                skipped += 1
                continue
            if not math.isfinite(amount):
                skipped += 1
                continue
        counts[fold(value)] += amount
        names.setdefault(fold(value), value)
    if skipped:
        notes.append(f"{skipped} rows without a number in {quantity} left out")
    return counts, names, notes


def reconcile(t: Takeoff, schedule: Counter, names: dict[str, str]) -> list[str]:
    """Names whose counted total and scheduled total agree, those that differ, and names counted but not scheduled."""

    def shown(key: str) -> str:
        return t.names.get(key) or names.get(key, key)

    agree = sorted((k for k in schedule if t.by_name.get(k, 0) == schedule[k]), key=shown)
    differ = sorted((k for k in schedule if t.by_name.get(k, 0) != schedule[k]), key=shown)
    extra = sorted((k for k in t.by_name if k not in schedule), key=shown)
    lines = []
    if agree:
        lines.append("agree: " + _listed([f"{shown(k)} {number(schedule[k])}" for k in agree]))
    if differ:
        items = [f"{shown(k)} counted {number(t.by_name.get(k, 0))}, scheduled {number(schedule[k])}" for k in differ]
        lines.append("differ: " + _listed(items, sep="; "))
    if extra:
        lines.append("counted, not in the schedule: " + _listed([f"{shown(k)} {number(t.by_name[k])}" for k in extra]))
    return lines


def reconcile_tags(t: Takeoff, schedule: Counter, names: dict[str, str], listed_by_name: bool) -> list[str]:
    """Scheduled tags found on the counted files, those found on none, and (when the tags were chosen by name)
    tags on the counted files that the schedule does not list."""
    found = sorted((k for k in schedule if t.by_name.get(k)), key=lambda k: names[k])
    missing = sorted((k for k in schedule if not t.by_name.get(k)), key=lambda k: names[k])
    lines = []
    if found:
        items = [
            f"{t.names.get(k, names[k])} ({number(t.by_name[k])} mention{'s' if t.by_name[k] != 1 else ''})"
            for k in found
        ]
        lines.append("on the counted files: " + _listed(items))
    if missing:
        lines.append("scheduled, on no counted file: " + _listed([names[k] for k in missing]))
    if listed_by_name:
        extra = sorted((k for k in t.by_name if k not in schedule), key=lambda k: t.names[k])
        if extra:
            lines.append("on the counted files, not in the schedule: " + _listed([t.names[k] for k in extra]))
    return lines


def _listed(items: list[str], sep: str = ", ") -> str:
    more = f"{sep}and {len(items) - MAX_NAMES} more" if len(items) > MAX_NAMES else ""
    return sep.join(items[:MAX_NAMES]) + more
