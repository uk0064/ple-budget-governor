"""Check primitives for engineering deliverables. Each returns a result dict and appends it as one JSON line to
LOG, so the harness can read what was checked; pass `rid` to tie a check to a recorded requirement.

Numbers are plain floats in one consistent unit system; the caller converts first.
"""

from __future__ import annotations

import json
import math
import os
import time

LOG = os.environ.get("PLE_CHECKS_LOG") or os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "checks.jsonl"
)
MAX_NAMED = 10
_quiet = False


def _num(x: float) -> str:
    return f"{x:.4g}"


def _result(
    check: str, rid: str | None, passed: bool | None, detail: str, margin: float | None = None, **extra
) -> dict:
    """The check's result, logged; `passed` is None when the check had nothing to judge against."""
    verdict = None if passed is None else bool(passed)
    result = {"check": check, "rid": rid, "passed": verdict, "detail": detail, "margin": margin, **extra}
    if not _quiet:
        try:
            os.makedirs(os.path.dirname(LOG) or ".", exist_ok=True)
            with open(LOG, "a", encoding="utf-8") as f:
                f.write(json.dumps({**result, "time": round(time.time(), 3)}, default=str) + "\n")
        except OSError:
            pass
    return result


def objective(name: str, value: float, sense: str = "min") -> dict:
    """Logs one refinement pass's value of a design objective (sense "min" or "max"), so the harness can tell
    when further passes stop paying."""
    if sense not in ("min", "max"):
        raise ValueError('sense must be "min" or "max"')
    v = float(value)
    if not math.isfinite(v):
        raise ValueError("value must be a finite number")
    return _result("objective", None, None, f"{name} = {_num(v)} ({sense})", objective=str(name), value=v, sense=sense)


def _names(items: list[str]) -> str:
    shown = ", ".join(items[:MAX_NAMED])
    return shown + (f" and {len(items) - MAX_NAMED} more" if len(items) > MAX_NAMED else "")


def _box_gap(a, b) -> float:
    """The distance between two axis-aligned boxes (xmin, ymin, zmin, xmax, ymax, zmax); 0 when they touch."""
    gaps = [max(0.0, b[i] - a[i + 3], a[i] - b[i + 3]) for i in range(3)]
    return math.sqrt(sum(g * g for g in gaps))


def clearance(a, b, minimum: float, rid: str | None = None) -> dict:
    """Whether two boxes are at least `minimum` apart."""
    gap = _box_gap(a, b)
    return _result("clearance", rid, gap >= minimum, f"gap {_num(gap)} against {_num(minimum)} required", gap - minimum)


def clashes(boxes: dict, rid: str | None = None, tolerance: float = 0.0) -> dict:
    """Every pair of named boxes that overlap by more than `tolerance` on all three axes."""
    items = sorted(boxes.items(), key=lambda kv: kv[1][0])
    found = []
    for i, (name_a, a) in enumerate(items):
        for name_b, b in items[i + 1 :]:
            if b[0] >= a[3] - tolerance:
                break
            if all(min(a[k + 3], b[k + 3]) - max(a[k], b[k]) > tolerance for k in range(3)):
                found.append(f"{name_a}/{name_b}")
    detail = f"{len(found)} clash{'es' if len(found) != 1 else ''}" + (f": {_names(found)}" if found else "")
    return _result("clashes", rid, not found, detail, -len(found))


def _segment_gap(p, q, r, s) -> float:
    """The shortest distance between segments pq and rs in 3D."""
    d1 = [q[i] - p[i] for i in range(3)]
    d2 = [s[i] - r[i] for i in range(3)]
    w = [p[i] - r[i] for i in range(3)]
    a, b, c = (sum(x * y for x, y in zip(u, v)) for u, v in ((d1, d1), (d1, d2), (d2, d2)))
    d, e = sum(x * y for x, y in zip(d1, w)), sum(x * y for x, y in zip(d2, w))
    denom = a * c - b * b
    sn, sd, tn, td = 0.0, denom, 0.0, denom
    if denom < 1e-12:
        sn, sd, tn, td = 0.0, 1.0, e, c
    else:
        sn, tn = b * e - c * d, a * e - b * d
        if sn < 0:
            sn, tn, td = 0.0, e, c
        elif sn > sd:
            sn, tn, td = sd, e + b, c
    if tn < 0:
        tn = 0.0
        sn, sd = (0.0, sd) if -d < 0 else ((sd, sd) if -d > a else (-d, a))
    elif tn > td:
        tn = td
        sn, sd = (0.0, sd) if -d + b < 0 else ((sd, sd) if -d + b > a else (-d + b, a))
    sc = 0.0 if abs(sn) < 1e-12 else sn / sd
    tc = 0.0 if abs(tn) < 1e-12 else tn / td
    gap = [w[i] + sc * d1[i] - tc * d2[i] for i in range(3)]
    return math.sqrt(sum(g * g for g in gap))


def _points(path) -> list[tuple[float, float, float]]:
    return [(float(p[0]), float(p[1]), float(p[2]) if len(p) > 2 else 0.0) for p in path]


def separation(path_a, path_b, minimum: float, rid: str | None = None) -> dict:
    """Whether two polylines (lists of points) stay at least `minimum` apart everywhere."""
    a, b = _points(path_a), _points(path_b)
    if len(a) < 2 or len(b) < 2:
        return _result("separation", rid, False, "each path needs at least two points")
    gap = min(_segment_gap(a[i], a[i + 1], b[j], b[j + 1]) for i in range(len(a) - 1) for j in range(len(b) - 1))
    return _result("separation", rid, gap >= minimum, f"closest {_num(gap)} against {_num(minimum)}", gap - minimum)


def loads_served(loads: dict, assignments: dict, capacities: dict, rid: str | None = None) -> dict:
    """Whether every load is assigned to a known source and no source carries more than its capacity."""
    problems = []
    unassigned = sorted(str(k) for k in loads if k not in assignments)
    unknown = sorted({str(v) for v in assignments.values() if v not in capacities})
    if unassigned:
        problems.append(f"unassigned: {_names(unassigned)}")
    if unknown:
        problems.append(f"unknown sources: {_names(unknown)}")
    carried: dict = {}
    for load, source in assignments.items():
        if load in loads and source in capacities:
            carried[source] = carried.get(source, 0.0) + float(loads[load])
    over = [f"{s} {_num(v)} of {_num(float(capacities[s]))}" for s, v in sorted(carried.items()) if v > capacities[s]]
    if over:
        problems.append(f"over capacity: {_names(over)}")
    spare = [(float(capacities[s]) - v) / float(capacities[s]) for s, v in carried.items() if capacities[s]]
    detail = "; ".join(problems) or f"{len(loads)} loads served"
    return _result("loads_served", rid, not problems, detail, min(spare) if spare else None)


def voltage_drop(
    amps: float,
    length: float,
    ohms_per_length: float,
    volts: float,
    phases: int = 1,
    power_factor: float = 1.0,
    reactance_per_length: float = 0.0,
    limit_pct: float | None = None,
    rid: str | None = None,
) -> dict:
    """Voltage drop in percent of `volts` over a one-way `length`, with resistance and reactance per unit length."""
    k = math.sqrt(3) if phases == 3 else 2.0
    sin = math.sqrt(max(0.0, 1 - power_factor**2))
    drop = k * amps * length * (ohms_per_length * power_factor + reactance_per_length * sin)
    pct = drop / volts * 100
    passed = None if limit_pct is None else pct <= limit_pct
    detail = f"{_num(drop)} V, {_num(pct)} % of {_num(volts)} V" + (
        f" against {_num(limit_pct)} %" if limit_pct is not None else " (no limit given)"
    )
    margin = None if limit_pct is None else limit_pct - pct
    limit = {} if limit_pct is None else {"limit": f"<= {_num(limit_pct)} %"}
    return _result("voltage_drop", rid, passed, detail, margin, value=pct, unit="%", **limit)


def _same_size(a, b) -> bool:
    norm = lambda s: str(s).strip().lower().replace(" ", "").replace("awg", "").replace("kcmil", "")
    return norm(a) == norm(b)


def ampacity(
    size,
    table_rows,
    required_amps: float,
    factors=(),
    rid: str | None = None,
    size_column: int = 0,
    amps_column: int = 1,
) -> dict:
    """Whether a conductor size's ampacity from a cited table, times the correction factors, covers the load."""
    for row in table_rows:
        if len(row) > max(size_column, amps_column) and _same_size(row[size_column], size):
            try:
                base = float(str(row[amps_column]).replace(",", ""))
            except ValueError:
                continue
            value = base * math.prod(float(f) for f in factors)
            detail = f"{size}: {_num(base)} A from the table, {_num(value)} A after factors, {_num(required_amps)} A required"
            return _result("ampacity", rid, value >= required_amps, detail, value - required_amps)
    return _result("ampacity", rid, False, f"{size} is not in the table")


def reconcile_counts(a: dict, b: dict, rid: str | None = None) -> dict:
    """Whether two counts by key agree, such as a schedule's against a drawing's."""
    differ = [
        f"{k} {a.get(k, 0)} against {b.get(k, 0)}"
        for k in sorted(set(a) | set(b), key=str)
        if a.get(k, 0) != b.get(k, 0)
    ]
    return _result("reconcile_counts", rid, not differ, "; ".join(differ[:MAX_NAMED]) or "counts agree", -len(differ))


def schedule_matches(schedule_tags, drawing_tags, rid: str | None = None) -> dict:
    """Whether the tags in a schedule and on the drawings are the same set."""
    sched, drawn = {str(t).strip() for t in schedule_tags}, {str(t).strip() for t in drawing_tags}
    problems = []
    if missing := sorted(sched - drawn):
        problems.append(f"not on the drawings: {_names(missing)}")
    if extra := sorted(drawn - sched):
        problems.append(f"not in the schedule: {_names(extra)}")
    return _result("schedule_matches", rid, not problems, "; ".join(problems) or f"{len(sched)} tags match")


def selftest() -> list[str]:
    """Runs every primitive on a case that must pass and one that must fail; returns what misbehaved."""
    global _quiet
    cases = [
        (
            "clearance",
            lambda: clearance((0, 0, 0, 1, 1, 1), (3, 0, 0, 4, 1, 1), 1),
            lambda: clearance((0, 0, 0, 1, 1, 1), (1.5, 0, 0, 2, 1, 1), 1),
        ),
        (
            "clashes",
            lambda: clashes({"a": (0, 0, 0, 1, 1, 1), "b": (2, 2, 2, 3, 3, 3)}),
            lambda: clashes({"a": (0, 0, 0, 2, 2, 2), "b": (1, 1, 1, 3, 3, 3)}),
        ),
        (
            "separation",
            lambda: separation([(0, 0, 0), (1, 0, 0)], [(0, 2, 0), (1, 2, 0)], 1),
            lambda: separation([(0, 0, 0), (1, 0, 0)], [(0, 0.5, 0), (1, 0.5, 0)], 1),
        ),
        (
            "loads_served",
            lambda: loads_served({"l": 1}, {"l": "s"}, {"s": 2}),
            lambda: loads_served({"l": 3}, {"l": "s"}, {"s": 2}),
        ),
        (
            "voltage_drop",
            lambda: voltage_drop(10, 10, 0.001, 120, limit_pct=3),
            lambda: voltage_drop(100, 500, 0.002, 120, limit_pct=3),
        ),
        ("ampacity", lambda: ampacity("2", [["2", "115"]], 100), lambda: ampacity("2", [["2", "115"]], 120)),
        (
            "reconcile_counts",
            lambda: reconcile_counts({"x": 1}, {"x": 1}),
            lambda: reconcile_counts({"x": 1}, {"x": 2}),
        ),
        ("schedule_matches", lambda: schedule_matches(["a"], ["a"]), lambda: schedule_matches(["a"], ["b"])),
    ]
    wrong = []
    _quiet = True
    try:
        for name, good, bad in cases:
            try:
                if not good()["passed"] or bad()["passed"]:
                    wrong.append(name)
            except Exception as exc:  # noqa: BLE001 - a broken primitive is reported, not raised
                wrong.append(f"{name}: {type(exc).__name__}: {exc}")
    finally:
        _quiet = False
    return wrong
