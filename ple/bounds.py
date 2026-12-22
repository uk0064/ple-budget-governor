"""Usual ranges for engineering quantities, to catch a unit slip or a misplaced decimal in a delivered table.

A column is checked only when its header names a known quantity and, for a quantity with units, a unit: a value
far outside the usual range is more often a wrong unit than a real design.
"""

import re
from dataclasses import dataclass

from ple.readback import Content
from ple.requirements import unit_from_header
from ple.units import UnitError, convert, format_value, parse_quantity

MAX_LINES_PER_FILE = 5


@dataclass(frozen=True)
class Bound:
    name: str
    words: re.Pattern
    unit: str  # "" for a pure number
    low: float
    high: float
    needs_unit: bool = True  # False: a header without a unit is read in `unit`
    unless: re.Pattern | None = None  # words that name another quantity with these words in it


def _w(pattern: str) -> re.Pattern:
    return re.compile(rf"\b(?:{pattern})\b")


BOUNDS: tuple[Bound, ...] = (
    Bound("voltage drop", _w(r"voltage drop|vd"), "%", 0, 10),
    Bound("power factor", _w(r"power factor|pf"), "", 0, 1, needs_unit=False),
    Bound("efficiency", _w(r"efficiency"), "%", 0, 100, needs_unit=False),
    Bound("relative humidity", _w(r"relative humidity|rh"), "%", 0, 100, needs_unit=False),
    Bound("basic wind speed", _w(r"basic wind speed|design wind speed|v ?ult"), "mph", 70, 250),
    Bound("wind speed", _w(r"wind speed"), "mph", 0, 250),
    Bound("wind pressure", _w(r"wind pressure|design pressure|velocity pressure|qz|qh"), "psf", -300, 300),
    Bound("unit shear", _w(r"unit shear|diaphragm shear"), "plf", -20000, 20000),
    Bound(
        "current",
        _w(r"ampacity|current|amps|fla|flc"),
        "A",
        0,
        6000,
        unless=_w(
            r"fault|short[ -]?circuit|sc|inrush|locked[ -]rotor|lra|starting|interrupting|aic|kaic|withstand"
            r"|let[ -]?through|available|surge|peak"
        ),
    ),
    Bound("flow", _w(r"flow|flow rate"), "gpm", 0, 2_000_000),
    Bound("velocity", _w(r"(?<!wind )velocity"), "ft/s", 0, 100),
    Bound("illuminance", _w(r"illuminance|light level|lux|footcandles?"), "lx", 0, 5000),
    Bound("sound level", _w(r"sound level|noise level|sound pressure level|spl"), "dB", 0, 140, needs_unit=False),
    Bound("settlement", _w(r"settlement"), "in", -12, 24),
    Bound(
        "bearing pressure", _w(r"bearing pressure|bearing capacity|allowable bearing|soil pressure"), "psf", 0, 30000
    ),
    Bound("coefficient of performance", _w(r"cop|coefficient of performance"), "", 0.5, 15, needs_unit=False),
    Bound("slope", _w(r"slope"), "%", -100, 100),
    Bound("drift ratio", _w(r"drift ratio"), "", 0, 0.1, needs_unit=False),
)


def _words(header: str) -> str:
    return " ".join(re.sub(r"[_\-./()\[\],:]+", " ", header.lower()).split())


def _bound_for(header: str) -> tuple[Bound, str] | None:
    """The quantity a header names and the unit its values are in; None when the column is not checked."""
    words = _words(header)
    unit = unit_from_header(header)
    for bound in BOUNDS:
        if not bound.words.search(words) or (bound.unless is not None and bound.unless.search(words)):
            continue
        if unit is None:
            return (bound, bound.unit) if not bound.needs_unit else None
        try:
            convert(parse_quantity("1", unit), bound.unit or "1")
        except (UnitError, ValueError):
            return None  # the header's unit is another kind of quantity: not this one
        return bound, unit
    return None


def _outside(bound: Bound) -> str:
    span = f"{format_value(bound.low)} to {format_value(bound.high)}" + (f" {bound.unit}" if bound.unit else "")
    return f"outside the usual range {span} for {bound.name}"


def check_value(label: str, value: float, unit: str) -> str | None:
    """`outside the usual range A to B U for <quantity>` for a value labelled like a known quantity and outside
    its range; None when it is in range, and when the label names no known quantity."""
    found = _bound_for(f"{label} ({unit})" if unit else label)
    if found is None:
        return None
    bound, unit = found
    try:
        value = convert(parse_quantity(f"{value!r}", unit), bound.unit or "1")
    except (UnitError, ValueError, TypeError):
        return None
    return None if bound.low <= value <= bound.high else _outside(bound)


def out_of_bounds(path: str, content: Content) -> list[str]:
    """Values in `content`'s tables outside the usual range of the quantity their column names, at most
    MAX_LINES_PER_FILE lines; the last says how many more there are."""
    lines: list[str] = []
    more = 0
    for table in content.tables:
        if not table.grid:
            continue
        header, rows = table.grid[0], table.grid[1:]
        where = f"{path}: " + (f"sheet {table.name} " if table.name else "")
        for col, head in enumerate(header):
            found = _bound_for(head or "")
            if found is None:
                continue
            bound, unit = found
            for n, row in enumerate(rows, start=2):
                raw = row[col].strip() if col < len(row) else ""
                try:
                    value = convert(parse_quantity(raw, unit), bound.unit or "1")
                except (UnitError, ValueError, TypeError):
                    continue
                if bound.low <= value <= bound.high:
                    continue
                if len(lines) >= MAX_LINES_PER_FILE:
                    more += 1
                    continue
                shown = f"{raw} {unit}".strip() if unit and not re.search(r"[A-Za-z%]", raw) else raw
                lines.append(f"{where}column `{head}` row {n} value {shown} is {_outside(bound)}; check its units")
    if more and lines:
        lines[-1] += f" ({more} more such values in this file)"
    return lines
