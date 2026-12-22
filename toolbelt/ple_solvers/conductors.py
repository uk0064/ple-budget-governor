"""Conductor areas and DC resistance computed from first principles, not copied from any code book.

AWG diameters follow the gauge's definition, d = 0.127 mm x 92^((36 - n) / 39), with 1/0 to 4/0 as n = 0 to -3;
kcmil sizes are thousands of circular mils (1 kcmil = 0.5067 mm2). Resistance is rho / A at 20 C corrected
linearly to the temperature asked for; `stranding` adds the extra length of the strands' lay (about 2 %).
"""

from __future__ import annotations

import math
import re

from .common import log

MM2_PER_KCMIL = 0.506707479
RESISTIVITY_20C = {"copper": 1 / 58.0, "aluminum": 0.028264}  # ohm mm2 per m (IACS copper, EC aluminium)
ALPHA_20C = {"copper": 0.00393, "aluminum": 0.00403}  # per K
_PER = {"m": 1.0, "km": 1000.0, "ft": 0.3048, "kft": 304.8}
_AWG = re.compile(r"^(?:#\s*)?(?P<n>\d{1,2}(?:/0)?|0{1,4})(?:\s*awg)?$", re.IGNORECASE)
_KCMIL = re.compile(r"^(?P<v>\d+(?:\.\d+)?)\s*(?:kcmil|mcm)$", re.IGNORECASE)
_MM2 = re.compile(r"^(?P<v>\d+(?:\.\d+)?)\s*(?:mm2|mm\^2|mm²|sq\.? ?mm)$", re.IGNORECASE)


def _gauge(text: str) -> int:
    n = text.strip().lower()
    if n.endswith("/0"):
        return 1 - int(n[:-2])
    if set(n) == {"0"}:
        return 1 - len(n)
    return int(n)


def diameter_mm(gauge: str) -> float:
    """Diameter of a solid AWG conductor, such as "4" or "4/0"."""
    m = _AWG.match(str(gauge).strip())
    if not m:
        raise ValueError(f"not an AWG size: {gauge!r}")
    return 0.127 * 92 ** ((36 - _gauge(m.group("n"))) / 39)


def area_mm2(size) -> float:
    """Cross-section of a conductor size given as AWG ("4", "#4", "4/0"), kcmil ("250 kcmil") or mm2 ("95 mm2")."""
    text = str(size).strip()
    if m := _MM2.match(text):
        return float(m.group("v"))
    if m := _KCMIL.match(text):
        return float(m.group("v")) * MM2_PER_KCMIL
    return math.pi / 4 * diameter_mm(text) ** 2


def kcmil(size) -> float:
    """The size's area in kcmil."""
    return area_mm2(size) / MM2_PER_KCMIL


def dc_resistance(
    size, material: str = "copper", temp_c: float = 75.0, per: str = "m", stranding: float = 1.0
) -> float:
    """DC resistance (ohm) of one conductor per `per` ("m", "km", "ft" or "kft") at `temp_c`."""
    if material not in RESISTIVITY_20C:
        raise ValueError(f"material is one of {', '.join(RESISTIVITY_20C)}")
    if per not in _PER:
        raise ValueError(f"per is one of {', '.join(_PER)}")
    ohm_m = RESISTIVITY_20C[material] / area_mm2(size) * (1 + ALPHA_20C[material] * (temp_c - 20)) * stranding
    value = ohm_m * _PER[per]
    log({"solver": "conductors.dc_resistance", "size": str(size), "material": material, "per": per, "value": value})
    return value


def resistance_rows(sizes, material: str = "copper", temp_c: float = 75.0, per: str = "kft", stranding: float = 1.02):
    """[[size, resistance], ...] for `size_conductor`'s resistance table, four significant figures each."""
    return [[str(s), f"{dc_resistance(s, material, temp_c, per, stranding):.4g}"] for s in sizes]
