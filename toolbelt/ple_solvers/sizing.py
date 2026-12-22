"""Conductor and conduit sizing from tables the caller cites from the project or a stated standard.

A table is a list of rows: [size, value], with any header rows (whose value is not a number) skipped. Sizes are
compared as written ("1/0", "250 kcmil"), and only sizes the tables list are ever chosen.
"""

from __future__ import annotations

import math

from .common import log


def _num(x: float) -> str:
    return f"{x:.4g}"


def _whole(x: float):
    return int(x) if float(x).is_integer() else x


def _key(size) -> str:
    return str(size).strip().lower().replace(" ", "").replace("awg", "").replace("kcmil", "").replace("mcm", "")


def _rows(table, size_column: int = 0, value_column: int = 1) -> list:
    """(size as written, value) for each row whose value is a number, in table order."""
    out = []
    for row in table:
        if len(row) <= max(size_column, value_column):
            continue
        try:
            out.append((str(row[size_column]).strip(), float(str(row[value_column]).replace(",", ""))))
        except ValueError:
            continue
    return out


def size_conductor(
    amps: float,
    length: float,
    volts: float,
    ampacity_rows,
    resistance_rows,
    phases: int = 1,
    power_factor: float = 1.0,
    vd_limit_pct: float = 3.0,
    factors=(),
    continuous: bool = False,
    sets: int = 1,
    length_per: float = 1.0,
    reactance_rows=None,
) -> dict:
    """The smallest listed conductor that carries the load after correction factors (125 % of it when
    `continuous`) and keeps the voltage drop over the one-way `length` within `vd_limit_pct`.

    Resistance (and reactance) tables give ohms per `length_per` units of length per conductor; `sets` says
    how many conductors share each phase. The result names which criterion governs: "ampacity",
    "voltage drop" or "both".
    """
    required = amps * (1.25 if continuous else 1.0)
    factor = math.prod(float(f) for f in factors) * sets
    ohms = {_key(s): v / length_per / sets for s, v in _rows(resistance_rows)}
    reactance = {_key(s): v / length_per / sets for s, v in _rows(reactance_rows or [])}
    k = math.sqrt(3) if phases == 3 else 2.0
    sin = math.sqrt(max(0.0, 1 - power_factor**2))
    candidates = sorted(_rows(ampacity_rows), key=lambda r: r[1])

    def drop_pct(size: str) -> float | None:
        r = ohms.get(_key(size))
        if r is None:
            return None
        return k * amps * length * (r * power_factor + reactance.get(_key(size), 0.0) * sin) / volts * 100

    by_ampacity = next((s for s, a in candidates if a * factor >= required), None)
    by_drop = next((s for s, _ in candidates if (d := drop_pct(s)) is not None and d <= vd_limit_pct), None)
    chosen, missing = None, []
    for size, base in candidates:
        if base * factor < required:
            continue
        drop = drop_pct(size)
        if drop is None:
            missing.append(size)
            continue
        if drop <= vd_limit_pct:
            chosen = (size, base, drop)
            break
    result = {
        "found": chosen is not None,
        "size": chosen[0] if chosen else None,
        "governs": None,
        "required_amps": required,
        "ampacity": chosen[1] * factor if chosen else None,
        "vd_pct": chosen[2] if chosen else None,
        "vd_limit_pct": vd_limit_pct,
        "by_ampacity": by_ampacity,
        "by_voltage_drop": by_drop,
    }
    if chosen:
        size = chosen[0]
        result["governs"] = (
            "both" if size == by_ampacity == by_drop else ("ampacity" if size == by_ampacity else "voltage drop")
        )
        result["detail"] = (
            f"{size}: {_num(chosen[1] * factor)} A after factors for {_num(required)} A, {_num(chosen[2])} % drop"
            f" against {_num(vd_limit_pct)} %; {result['governs']} governs"
        )
    else:
        notes = [f"no listed size carries {_num(required)} A within {_num(vd_limit_pct)} % drop"]
        if missing:
            notes.append(f"{', '.join(missing)} has no resistance in the table")
        if sets == 1:
            notes.append("try parallel sets")
        result["detail"] = "; ".join(notes)
    log({"solver": "size_conductor", **{k: result[k] for k in ("found", "size", "governs", "detail")}})
    return result


def conduit_size(conductor_areas, conduit_rows, fill_pct: float | None = None) -> dict:
    """The smallest listed conduit whose internal area at the fill limit holds the conductors: 53 % for one
    conductor, 31 % for two and 40 % for more, unless `fill_pct` is given."""
    areas = [float(a) for a in conductor_areas]
    total = sum(areas)
    limit = fill_pct if fill_pct is not None else (53 if len(areas) == 1 else 31 if len(areas) == 2 else 40)
    choice = next(
        ((s, a) for s, a in sorted(_rows(conduit_rows), key=lambda r: r[1]) if a * limit / 100 >= total), None
    )
    result = {
        "found": choice is not None,
        "size": choice[0] if choice else None,
        "fill_pct": total / choice[1] * 100 if choice else None,
        "limit_pct": _whole(limit),
        "detail": (
            f"{choice[0]}: {_num(total / choice[1] * 100)} % fill against {_num(limit)} %"
            if choice
            else f"no listed conduit holds {_num(total)} at {_num(limit)} % fill"
        ),
    }
    log({"solver": "conduit_size", **{k: result[k] for k in ("found", "size", "detail")}})
    return result
