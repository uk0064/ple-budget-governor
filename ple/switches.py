"""On/off switches for the harness's protective components, read from PLE_OFF."""

import os
from collections.abc import Mapping

SWITCHES = (
    "guard",
    "issue",
    "audit",
    "nudge",
    "budget",
    "retry",
    "profile",
    "docs",
    "checklist",
    "reqs",
    "calc",
    "resolve",
    "shortnote",
    "states",
    "standstill",
    "sendback",
    "cache",
    "probe",
    "trace",
    "kb",
    "spill",
    "checks",
    "solvers",
    "bounds",
    "ledger",
    "coverage",
    "count",
    "calcsheet",
    "review",
    "authority",
    "closure",
    "skills",
    "reverify",
    "calcbounds",
    "crossfile",
    "imports",
    "actions",
    "finalmap",
    "lean",
    "effort",
    "playbook",
    "plateau",
    "digest",
    "rank",
    "rollback",
    "probeos",
    "subagents",
    "reextract",
    "reviewgrade",
    "parallel",
    "checker",
    "exectest",
    "stubs",
    "exitchecks",
    "scoped",
    "mcprank",
    "richread",
    "pdflen",
    "manifestlog",
    "packages",
    "doclevels",
    "bashdesk",
    "objective",
    "allstubs",
    "ifcwrite",
    "docexit",
    "checkexit",
    "namehint",
    "stepeffort",
    "serveroute",
    "checkertest",
    "ocrinferred",
    "clauseorder",
    "reextractall",
    "calccheck",
    "assumptionsin",
    "optional",
    "stagecompact",
    "imagetext",
    "draftfirst",
    "keepreads",
    "provenance",
    "asks",
    "escalate",
    "hashstamp",
    "headeronly",
    "independent",
)


def _off(environ: Mapping[str, str] | None) -> list[str]:
    env = os.environ if environ is None else environ
    return [part.strip().lower() for part in env.get("PLE_OFF", "").split(",") if part.strip()]


def enabled(name: str, environ: Mapping[str, str] | None = None) -> bool:
    """Whether switch `name` is on: every switch is on unless PLE_OFF names it."""
    if name not in SWITCHES:
        raise ValueError(f"unknown switch {name!r}; switches are {', '.join(SWITCHES)}")
    return name not in _off(environ)


def unknown_off(environ: Mapping[str, str] | None = None) -> list[str]:
    """Names in PLE_OFF that are not switches, so a typo can be reported instead of ignored."""
    return [name for name in _off(environ) if name not in SWITCHES]
