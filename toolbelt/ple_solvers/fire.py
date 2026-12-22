"""Fire sprinkler hydraulics: head flow from its K-factor, and Hazen-Williams friction loss, in US or SI units."""

from __future__ import annotations

import math

from .common import log


def sprinkler_flow(k: float, pressure: float) -> float:
    """Flow of a head with K-factor `k` at `pressure`: Q = K x sqrt(P) (gpm and psi, or L/min and bar)."""
    flow = k * math.sqrt(pressure)
    log({"solver": "fire.sprinkler_flow", "k": k, "pressure": pressure, "value": flow})
    return flow


def sprinkler_pressure(k: float, flow: float) -> float:
    """Pressure a head with K-factor `k` needs to discharge `flow`: P = (Q / K)^2."""
    pressure = (flow / k) ** 2
    log({"solver": "fire.sprinkler_pressure", "k": k, "flow": flow, "value": pressure})
    return pressure


def hazen_williams_psi(flow_gpm: float, c: float, diameter_in: float, length_ft: float = 1.0) -> float:
    """Friction loss (psi) over `length_ft` of pipe with inside diameter `diameter_in` inches and roughness C:
    p = 4.52 Q^1.85 / (C^1.85 d^4.87) per foot. Add fittings as equivalent length."""
    loss = 4.52 * flow_gpm**1.85 / (c**1.85 * diameter_in**4.87) * length_ft
    log({"solver": "fire.hazen_williams_psi", "flow_gpm": flow_gpm, "c": c, "d_in": diameter_in, "value": loss})
    return loss


def hazen_williams_bar(flow_lpm: float, c: float, diameter_mm: float, length_m: float = 1.0) -> float:
    """Friction loss (bar) over `length_m` of pipe with inside diameter `diameter_mm` and roughness C:
    p = 6.05e5 Q^1.85 / (C^1.85 d^4.87) per metre, Q in L/min."""
    loss = 6.05e5 * flow_lpm**1.85 / (c**1.85 * diameter_mm**4.87) * length_m
    log({"solver": "fire.hazen_williams_bar", "flow_lpm": flow_lpm, "c": c, "d_mm": diameter_mm, "value": loss})
    return loss


def elevation_psi(rise_ft: float) -> float:
    """Pressure (psi) to lift water `rise_ft` feet: 0.433 psi per foot."""
    return 0.433 * rise_ft
