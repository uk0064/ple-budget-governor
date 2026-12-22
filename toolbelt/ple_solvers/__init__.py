"""Solvers for engineering deliverables, uploaded by the harness."""

from __future__ import annotations

from . import common, conductors, fire, hvac
from .routing import route, route_many, steiner
from .sizing import conduit_size, size_conductor

__all__ = [
    "conductors",
    "conduit_size",
    "fire",
    "hvac",
    "route",
    "route_many",
    "selftest",
    "size_conductor",
    "steiner",
]


def selftest() -> list[str]:
    """Runs each solver on a small case with a known answer; returns what misbehaved."""
    amps = [["4", "70"], ["2", "95"]]
    ohms = [["4", "0.31"], ["2", "0.19"]]
    cases = [
        ("route", lambda: route((0, 0, 0), (4, 0, 0), {"b": (1, -1, -1, 3, 1, 1)}, step=1)["length"] == 6),
        ("route_many", lambda: route_many([{"name": "a", "start": (0, 0, 0), "goal": (2, 0, 0)}])["failed"] == []),
        ("size_conductor", lambda: size_conductor(80, 10, 240, amps, ohms, length_per=1000)["size"] == "2"),
        ("conduit_size", lambda: conduit_size([0.1], [["1/2", "0.3"]])["size"] == "1/2"),
        ("steiner", lambda: steiner([(0, 0, 0), (4, 0, 0), (2, 2, 0)], step=1)["length"] == 6),
        ("hvac", lambda: hvac.chilled_water_gpm(120_000, 10) == 24),
        ("fire", lambda: fire.sprinkler_flow(5.6, 16) == 5.6 * 4),
        ("conductors", lambda: abs(conductors.area_mm2("4/0") - 107.2) < 0.1),
    ]
    wrong = []
    common.quiet = True
    try:
        for name, case in cases:
            try:
                if not case():
                    wrong.append(name)
            except Exception as exc:  # noqa: BLE001 - a broken solver is reported, not raised
                wrong.append(f"{name}: {type(exc).__name__}: {exc}")
    finally:
        common.quiet = False
    return wrong
