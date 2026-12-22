"""The shipped switches plus three that ship off, in one scripted trial: the parts that keep facts, the source
check and the ask review together. The trial reads a project file, writes a first version, compacts, rewrites the deliverable and finishes; the
compaction saves the cut outputs and the check note carries the source check and the ask review."""

import json
from pathlib import Path

import yaml

from ple import keepreads
from tests.sse import chat_sse
from tests.test_closing import is_notes_request, long_bash
from tests.test_e2e_guard import run_scripted, write
from tests.test_e2e_states import last_user

NEW = ("provenance", "asks", "escalate")
SHIPPED_OFF = yaml.safe_load(Path("submission.yaml").read_text())["env"]["PLE_OFF"].split(",")
TREATMENT_OFF = ",".join(s for s in SHIPPED_OFF if s not in NEW)
FINAL = "# Feeder review\n\n" + " ".join(
    f"Panel DP-9 feeder {n} holds licence LIC-48213 at its rating." for n in range(25)
)
REPLY = {"missing": [{"ask": "list the spare ways", "why": "none listed"}], "conclusions": [], "absent": []}


def is_side_call(request) -> bool:
    return "You review an engineer's deliverables" in str(request["messages"][0]["content"])


def test_the_treatment_turns_on_exactly_the_new_switches():
    assert set(SHIPPED_OFF) - set(TREATMENT_OFF.split(",")) == set(NEW)


async def test_a_treatment_trial_runs_every_new_part(tmp_path):
    root = tmp_path / "work"
    (root / "input").mkdir(parents=True)
    (root / "input" / "panel.txt").write_text("Panel DP-2 feeds AHU-1 under licence LIC-20417.\n")
    target = root / "out" / "review.md"
    turns = [
        chat_sse(tool_call=("read_file", {"path": str(root / "input" / "panel.txt")}), usage=(100, 20, 0)),
        write(target, "# Feeder review\n\nDraft."),
        *[long_bash() for _ in range(12)],
        long_bash((3_000, 10, 0)),  # over the compaction point, with a first version written
        chat_sse(text="notes: panel DP-2, licence LIC-20417"),
        write(target, FINAL),
        chat_sse(text="done"),
        chat_sse(text=json.dumps(REPLY)),
        chat_sse(text="done again"),
        chat_sse(text="last"),
        chat_sse(text="very last"),
    ]
    env = {
        "PLE_OFF": TREATMENT_OFF,
        "TOKEN_BUDGET": "100",
        "COMPACT_AT_TOKENS": "2000",
        "PLE_OUTPUTS_DIR": str(root / "ple-outputs"),
    }
    result, model, _ = await run_scripted(tmp_path, turns, f"Write `{target}` reviewing the panel feeders.", env=env)
    notes = next(r for r in model.requests if is_notes_request(r))
    assert keepreads.KEEP_EXACT in notes["messages"][-1]["content"]
    assert sorted(p.name for p in (root / "ple-outputs").iterdir()) == ["read-001.txt"]
    assert not [t for t in model.requests[0].get("tools", []) if t["function"]["name"].startswith("kb_")]
    at = next(i for i, r in enumerate(model.requests) if is_side_call(r))
    note = last_user(model.requests[at + 1])
    assert "DP-9" in note and "LIC-48213" in note
    assert "- Not answered: list the spare ways (none listed)" in note
    for kind in ("compaction: at", "keepreads:", "provenance:", "asks: 1 missing"):
        assert any(line.startswith(f"ple: {kind}") for line in result.logs), kind
