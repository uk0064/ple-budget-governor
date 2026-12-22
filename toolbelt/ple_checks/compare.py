"""`compare`: a value with units against a limit written as for the requirement tool.

It uses the harness's own unit table and limit grammar (`units` and `limits`, which the harness adds to this
package when it uploads it), so a value the requirement tool would accept is read the same way here.
"""

from __future__ import annotations

from . import checks
from .limits import holds, parse_limit
from .units import UnitError, convert, format_quantity, parse_quantity


def _quantities(value, unit: str) -> list:
    values = value if isinstance(value, (list, tuple)) else [value]
    return [parse_quantity(v, unit) for v in values]


def compare(value, limit: str, rid: str | None = None) -> dict:
    """Whether `value` meets `limit`, such as `<= 3 %`, `>= 12 in`, `= 480 V ± 5 %` or `between 10 ft and
    20 ft`. A bare number takes the limit's unit. With `count = 24` or `sum <= 150 kW`, give a list. The margin
    is in the limit's unit: how far inside the limit the value is, negative when it fails."""
    try:
        lim = parse_limit(limit)
        if lim.aggregate == "count":
            values = value if isinstance(value, (list, tuple)) else [value]
            q = parse_quantity(len([v for v in values if str(v).strip()]))
        else:
            found = _quantities(value, lim.unit)
            q = found[0]
            for more in found[1:]:
                q = q + more
            if len(found) > 1 and lim.aggregate != "sum":
                raise ValueError("give one value, or a list with a count or sum limit")
        passed = holds(lim, q)
    except (ValueError, UnitError) as exc:
        return checks._result("compare", rid, False, f"cannot compare: {exc}")
    unit = lim.unit
    v = convert(q, unit)
    low = convert(lim.low, unit) if lim.low is not None else None
    high = convert(lim.high, unit) if lim.high is not None else None
    if lim.op == "==":
        margin = -abs(v - low)
    else:
        sides = ([v - low] if low is not None else []) + ([high - v] if high is not None else [])
        margin = min(sides)
    shown = format_quantity(q, unit)
    detail = f"{shown} {'meets' if passed else 'does not meet'} {lim.text}"
    return checks._result("compare", rid, passed, detail, round(margin, 12), value=shown, limit=lim.text)


def selftest() -> list[str]:
    """`compare` on a value that meets its limit, one that does not, and one in other units."""
    checks._quiet, quiet = True, checks._quiet
    try:
        wrong = []
        if not compare("2.8 %", "<= 3 %")["passed"]:
            wrong.append("compare: 2.8 % should meet <= 3 %")
        if compare("3.4 %", "<= 3 %")["passed"]:
            wrong.append("compare: 3.4 % should not meet <= 3 %")
        if not compare("1.1 ft", ">= 12 in")["passed"]:
            wrong.append("compare: 1.1 ft should meet >= 12 in")
        return wrong
    except Exception as exc:  # noqa: BLE001 - a self-test reports, never raises
        return [f"compare: {type(exc).__name__}: {exc}"]
    finally:
        checks._quiet = quiet
