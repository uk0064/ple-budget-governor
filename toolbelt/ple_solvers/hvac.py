"""Cooling-load arithmetic: sensible load, supply airflow and chilled-water flow, in US or SI units.

The factors are for standard air and water; pass the project's own factor when it states one (an altitude
correction, a glycol mix).
"""

from __future__ import annotations

from .common import log

AIR_BTUH_PER_CFM_F = 1.08  # 0.075 lb/ft3 x 60 min/h x 0.24 Btu/lb F
WATER_BTUH_PER_GPM_F = 500.0  # 8.33 lb/gal x 60 min/h x 1 Btu/lb F
AIR_KJ_PER_M3_K = 1.2 * 1.006  # 1.2 kg/m3 x 1.006 kJ/kg K
WATER_KJ_PER_L_K = 4.186
BTUH_PER_TON = 12_000.0
KW_PER_TON = 3.51685
BTUH_PER_KW = 3412.14


def _logged(name: str, value: float, **inputs) -> float:
    log({"solver": f"hvac.{name}", "value": value, **inputs})
    return value


def sensible_load_btuh(cfm: float, delta_t_f: float, factor: float = AIR_BTUH_PER_CFM_F) -> float:
    """Sensible heat (Btu/h) that `cfm` of air carries across a temperature difference of `delta_t_f` F."""
    return _logged("sensible_load_btuh", factor * cfm * delta_t_f, cfm=cfm, delta_t_f=delta_t_f)


def airflow_cfm(load_btuh: float, delta_t_f: float, factor: float = AIR_BTUH_PER_CFM_F) -> float:
    """Supply airflow (CFM) that removes a sensible `load_btuh` with a supply-to-return difference of `delta_t_f` F."""
    return _logged("airflow_cfm", load_btuh / (factor * delta_t_f), load_btuh=load_btuh, delta_t_f=delta_t_f)


def chilled_water_gpm(load_btuh: float, delta_t_f: float, factor: float = WATER_BTUH_PER_GPM_F) -> float:
    """Chilled-water flow (GPM) that carries `load_btuh` with a water temperature rise of `delta_t_f` F."""
    return _logged("chilled_water_gpm", load_btuh / (factor * delta_t_f), load_btuh=load_btuh, delta_t_f=delta_t_f)


def sensible_load_kw(airflow_m3s: float, delta_t_k: float, factor: float = AIR_KJ_PER_M3_K) -> float:
    """Sensible heat (kW) that `airflow_m3s` of air carries across `delta_t_k` K."""
    return _logged("sensible_load_kw", factor * airflow_m3s * delta_t_k, airflow_m3s=airflow_m3s, delta_t_k=delta_t_k)


def airflow_m3s(load_kw: float, delta_t_k: float, factor: float = AIR_KJ_PER_M3_K) -> float:
    """Supply airflow (m3/s) that removes a sensible `load_kw` across `delta_t_k` K."""
    return _logged("airflow_m3s", load_kw / (factor * delta_t_k), load_kw=load_kw, delta_t_k=delta_t_k)


def chilled_water_lps(load_kw: float, delta_t_k: float, factor: float = WATER_KJ_PER_L_K) -> float:
    """Chilled-water flow (L/s) that carries `load_kw` with a water temperature rise of `delta_t_k` K."""
    return _logged("chilled_water_lps", load_kw / (factor * delta_t_k), load_kw=load_kw, delta_t_k=delta_t_k)


def tons(load_btuh: float) -> float:
    """Refrigeration tons for a load in Btu/h."""
    return load_btuh / BTUH_PER_TON
