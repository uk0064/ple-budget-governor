"""Eligibility checks on submission.yaml and the repo layout the build relies on."""

import re
from pathlib import Path

import yaml

SUB = yaml.safe_load(Path("submission.yaml").read_text())

SPONSORED = {
    "gemini-4-argon",
    "gemini-4-carbon",
    "gemini-4-neon",
    "gemini-4-hydrogen",
    "gemini-3.8-flash",
    "gemini-3.1-pro-preview",
    "claude-opus-5-5",
    "gpt-oss-120b",
    "glm-5.2",
    "gemma-4-26b",
    "llama-4-maverick",
}


def test_model_is_sponsored_neon():
    assert SUB["model_api"] == "google-cloud/gemini-4-neon"
    assert SUB["model_api"].removeprefix("google-cloud/") in SPONSORED


def test_name_format():
    assert re.fullmatch(r"[a-z0-9][a-z0-9-]{1,38}", SUB["name"])


def test_only_known_fields_and_size():
    assert set(SUB) <= {"name", "model_api", "install", "serve", "env"}
    assert Path("submission.yaml").stat().st_size <= 16 * 1024


def test_env_has_no_secrets_or_dev_switches():
    for key, value in (SUB.get("env") or {}).items():
        assert isinstance(value, str)
        assert not re.search(r"(^|_)(KEY|TOKEN|SECRET|PASSWORD)$", key, re.IGNORECASE), key
        assert not key.startswith("PLE_CASSETTE")


# the parts our paid runs measured and found worth their cost; a new switch ships off until a run turns it on
MEASURED_ON = {
    "guard", "issue", "audit", "nudge", "budget", "retry", "profile", "resolve", "shortnote", "states", "standstill",
    "cache", "probe", "trace", "imagetext", "draftfirst", "keepreads", "hashstamp",
}  # fmt: skip
# on without a run of its own: it acts only on an answer given with nothing delivered before a first version is
# due, which no Flash trial in 108 gave, so it cannot change a Flash score; a model that stops early needs it
ON_UNMEASURED = {"sendback"}


def test_the_entry_ships_only_measured_parts_on_and_names_only_real_switches():
    from ple.switches import SWITCHES

    off = SUB["env"]["PLE_OFF"].split(",")
    assert off[:4] == ["docs", "checklist", "reqs", "calc"]  # the engineering records, measured and turned off
    assert set(off) <= set(SWITCHES) and len(off) == len(set(off))
    assert set(SWITCHES) - set(off) == MEASURED_ON | ON_UNMEASURED


def test_no_code_in_excluded_folders():
    # The build drops top-level folders with these names, so harness code placed there would vanish. The scripts a
    # model wrote in a dev run are kept there as part of its artifacts, under each task's files/.
    for d in Path(".").iterdir():
        if d.is_dir() and re.fullmatch(r"(?i)(dev[-_]?)?artifacts?", d.name):
            code = [p for p in d.rglob("*.py") if p.relative_to(d).parts[1:2] != ("files",)]
            assert not code, code[:3]


def test_harness_entry_is_serve():
    import harness
    import serve

    assert harness.solve is serve.solve
