"""Checks for engineering deliverables, uploaded by the harness; see `checks` for the primitives."""

from __future__ import annotations

from . import checks
from .checks import (
    ampacity,
    clashes,
    clearance,
    loads_served,
    objective,
    reconcile_counts,
    schedule_matches,
    separation,
    voltage_drop,
)

try:
    from . import compare as _compare
except ImportError:  # `units` and `limits` are added when the harness uploads the package
    _compare = None
compare = _compare.compare if _compare is not None else None


def selftest() -> list[str]:
    """Runs every check on a case that must pass and one that must fail; returns what misbehaved."""
    wrong = checks.selftest()
    if _compare is None:
        return [*wrong, "compare: the units and limits modules are missing"]
    return wrong + _compare.selftest()


__all__ = [
    "ampacity",
    "clashes",
    "clearance",
    "compare",
    "loads_served",
    "objective",
    "reconcile_counts",
    "schedule_matches",
    "selftest",
    "separation",
    "voltage_drop",
]
