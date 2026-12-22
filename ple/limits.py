"""Limits with units: the grammar the requirement tool and the uploaded check library share.

A limit such as `<= 3 %`, `>= 12 in`, `= 480 V ± 5 %` or `between 10 ft and 20 ft` is parsed into bounds with
units; values are compared in SI units, so `1.1 ft` meets `>= 12 in`. This module imports only `ple.units`,
so the harness can upload both to the task container.
"""

import re
from dataclasses import dataclass

from ple.units import Quantity, UnitError, convert, format_quantity, parse_quantity

LENIENT = 1e-9  # relative slack on non-strict bounds
EQUAL = 1e-6  # relative tolerance of a plain `=`

ACCEPTED = (
    "write the limit as one of: `<= 3 %`, `< 3 %`, `>= 12 in`, `> 12 in`, `= 480 V`, `= 480 V ± 5 %`, "
    "`between 10 ft and 20 ft`, `10–20 ft`, `count = 24` or `sum <= 150000 USD`"
)

_AGGREGATE = re.compile(r"^(count|sum|total)\b\s*", re.IGNORECASE)
_PLUS_MINUS = re.compile(r"^(?:==?\s*)?(?P<v>.+?)\s*(?:±|\+/-|\+-)\s*(?P<t>.+)$")
_BETWEEN = re.compile(r"^between\s+(?P<a>.+?)\s+and\s+(?P<b>.+)$", re.IGNORECASE)
_TO = re.compile(r"^(?P<a>.+?)\s+to\s+(?P<b>.+)$", re.IGNORECASE)
_DASH = re.compile(r"^(?P<a>[-+]?\d[\d,]*(?:\.\d+)?\s*[^\d\s–-]*)\s*[–-]\s*(?P<b>[-+]?\d.*)$")
_PREFIXES = (
    ("<=", r"<=|≤|=<|\bmax(?:imum)?(?:\s+of)?\b|\bat most\b|\bno more than\b|\bnot more than\b|\bup to\b"),
    (">=", r">=|≥|=>|\bmin(?:imum)?(?:\s+of)?\b|\bat least\b|\bno less than\b|\bnot less than\b"),
    ("<", r"<"),
    (">", r">"),
    ("==", r"==|="),
)


@dataclass(frozen=True)
class Limit:
    op: str  # "<=", "<", ">=", ">", "==" or "between"
    low: Quantity | None
    high: Quantity | None
    unit: str  # the unit the limit was written in, for display
    aggregate: str  # "", "count" or "sum"
    text: str  # the limit as the harness reads it, such as `<= 3 %`

    @property
    def dim(self) -> tuple[int, ...]:
        return (self.low or self.high).dim


def _number(value: float, unit: str) -> Quantity:
    return parse_quantity(value, unit)


def _bounds(s: str) -> tuple[str, Quantity | None, Quantity | None, str] | None:
    if m := _PLUS_MINUS.match(s):
        v = parse_quantity(m.group("v"))
        unit, centre, t = v.unit, convert(v, v.unit), m.group("t").strip()
        if t.endswith("%") and unit not in ("%", "pct", "percent"):
            spread = abs(centre) * float(t[:-1].strip().replace(",", "")) / 100
        else:
            spread = abs(convert(parse_quantity(t, unit), unit))
        return "between", _number(centre - spread, unit), _number(centre + spread, unit), unit
    m = _BETWEEN.match(s)
    if m is None and not any(re.match(rf"^(?:{p})", s, re.IGNORECASE) for _, p in _PREFIXES):
        m = _TO.match(s) or _DASH.match(s)
    if m:
        b = parse_quantity(m.group("b"))
        a = parse_quantity(m.group("a"), b.unit)
        if a.dim != b.dim:
            raise ValueError(f"between needs both bounds in one kind of unit, not {m.group('a')} and {m.group('b')}")
        low, high = sorted((a, b), key=lambda q: q.si)
        return "between", low, high, b.unit
    for op, pattern in _PREFIXES:
        if m := re.match(rf"^(?:{pattern})\s*:?\s*", s, re.IGNORECASE):
            q = parse_quantity(s[m.end() :])
            low = q if op in (">=", ">", "==") else None
            high = q if op in ("<=", "<", "==") else None
            return op, low, high, q.unit
    return None


def show(q: Quantity, unit: str) -> str:
    return format_quantity(q, unit)


def parse_limit(text: str) -> Limit:
    """The limit `text` states; raises ValueError naming the accepted forms when it cannot be read."""
    raw = str(text or "").strip()
    s = raw.replace("−", "-")
    aggregate = ""
    if m := _AGGREGATE.match(s):
        aggregate = "count" if m.group(1).lower() == "count" else "sum"
        s = s[m.end() :]
    try:
        found = _bounds(s) if s else None
    except UnitError as exc:
        raise ValueError(f"cannot read the limit `{raw}`: {exc}; {ACCEPTED}") from None
    if found is None:
        raise ValueError(f"cannot read the limit `{raw}`; {ACCEPTED}")
    op, low, high, unit = found
    if aggregate == "count" and (low or high).dim != parse_quantity("1").dim:
        raise ValueError(f"a count is a plain number, not `{raw}`; {ACCEPTED}")
    if op == "between":
        shown = f"between {show(low, unit)} and {show(high, unit)}"
    else:
        shown = f"{'=' if op == '==' else op} {show(low or high, unit)}"
    return Limit(op, low, high, unit, aggregate, f"{aggregate} {shown}" if aggregate else shown)


def holds(limit: Limit, value: Quantity) -> bool:
    """Whether `value` meets `limit`; raises UnitError when the two are different kinds of quantity."""
    if value.dim != limit.dim:
        raise UnitError(f"{value.unit or 'a plain number'} is not comparable with {limit.unit or 'a plain number'}")

    def at_most(a: Quantity, b: Quantity) -> bool:
        return a.si <= b.si + LENIENT * max(abs(a.si), abs(b.si))

    if limit.op == "<=":
        return at_most(value, limit.high)
    if limit.op == "<":
        return value.si < limit.high.si
    if limit.op == ">=":
        return at_most(limit.low, value)
    if limit.op == ">":
        return value.si > limit.low.si
    if limit.op == "==":
        return abs(value.si - limit.low.si) <= EQUAL * max(abs(value.si), abs(limit.low.si))
    return at_most(limit.low, value) and at_most(value, limit.high)


def miss(limit: Limit, value: Quantity) -> float:
    """How far `value` misses `limit`, relative to the bound it misses; 0 when it meets it."""
    if holds(limit, value):
        return 0.0

    def rel(gap: float, bound: Quantity) -> float:
        return max(0.0, gap) / max(abs(bound.si), 1e-12)

    if limit.op in ("<=", "<"):
        return rel(value.si - limit.high.si, limit.high)
    if limit.op in (">=", ">"):
        return rel(limit.low.si - value.si, limit.low)
    if limit.op == "==":
        return rel(abs(value.si - limit.low.si), limit.low)
    return rel(limit.low.si - value.si, limit.low) + rel(value.si - limit.high.si, limit.high)


def self_test(limit: Limit) -> tuple[Quantity, Quantity]:
    """A value that should meet `limit` and one that should not, offset from the bound by a tenth of it."""
    unit = limit.unit
    if limit.op == "between":
        low, high = convert(limit.low, unit), convert(limit.high, unit)
        step = 0.1 * (high - low) or 0.1 * abs(high) or 1.0
        return _number((low + high) / 2, unit), _number(high + step, unit)
    bound = convert(limit.low or limit.high, unit)
    step = 0.1 * abs(bound) or 1.0
    if limit.op in ("<=", "<"):
        return _number(bound - step, unit), _number(bound + step, unit)
    if limit.op in (">=", ">"):
        return _number(bound + step, unit), _number(bound - step, unit)
    return _number(bound, unit), _number(bound + step, unit)


def same_limit(a: Limit, b: Limit) -> bool:
    """Whether two limits say the same thing, in whatever units each was written."""
    if a.op != b.op or a.aggregate != b.aggregate or a.dim != b.dim:
        return False

    def equal(x: Quantity | None, y: Quantity | None) -> bool:
        if x is None or y is None:
            return x is y
        return abs(x.si - y.si) <= EQUAL * max(abs(x.si), abs(y.si))

    return equal(a.low, b.low) and equal(a.high, b.high)
