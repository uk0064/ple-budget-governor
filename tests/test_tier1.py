"""Tier 1: the records a stage-level run logged, scored against labels made by hand."""

import json

from eval import tier1
from tests.test_labels import SPLITS
from tests.test_report import run_of


def logged(kind, entry):
    return f"harness: ple: {kind}: {json.dumps(entry)}"


def test_tier1_scores_records_against_labels(tmp_path):
    log = [
        logged("manifest", {"path": "/work/output/a.csv", "required": True, "status": "issued"}),
        logged("manifest", {"path": "/work/output/helper.py", "required": True, "status": "written"}),
        logged("flagged", {"path": "specs/QX_RevA.pdf", "why": "older version"}),
        logged("record", {"id": "R1", "kind": "hard", "text": "QX feeder voltage drop", "limit": "<= 3 %"}),
        logged("record", {"id": "R2", "kind": "hard", "text": "QX panel rating", "limit": "<= 225 A"}),
    ]
    run = run_of(tmp_path / "r1", [("feeder-table", 0.4, log, 1), ("quay-wall-check", 0.0, ["harness: QX"], 0)])
    labels = {
        "feeder-table": {
            "paths": ["/work/output/a.csv", "/work/output/b.json"],
            "superseded": ["specs/QX_RevA.pdf", "dwg/QX-E-1_RevB.pdf"],
            "hard": [
                {"limit": "<= 3.0 %", "words": ["voltage", "drop"]},
                {"limit": ">= 2 hr", "words": ["fire", "rating"]},
            ],
        },
        "quay-wall-check": {"paths": ["/work/output/q.md"], "superseded": [], "hard": []},
    }
    (row,) = tier1.score(run, labels, splits=SPLITS)
    assert row == {
        "task": "feeder-table",
        "paths_found": 1 / 2,
        "paths_extra": 1,
        "superseded_found": 1 / 2,
        "hard_found": 1 / 2,
    }
    text = tier1.render([row])
    assert text.splitlines()[-1] == "mean: paths 0.50, superseded 0.50, hard requirements 0.50 over 1 task"
