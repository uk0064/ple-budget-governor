"""Behaviour counts per trial (eval/behaviour.py): from the agent log, the transcript and the delivered files;
never the grader's files, never a held-out trial."""

import json

from eval.behaviour import load_run, render

SPLITS = {"held_out": ["quay-wall-check"], "disciplines": {"pump-schedule": "Mechanical", "quay-wall-check": "Civil"}}
LOG = [
    "harness: ple: compaction: deferred until the first version",
    "harness: ple: compaction: at 22%, first version: no",
    "harness: ple: first-version-late: 30%, missing 1",
    "harness: ple: first-version-late: 35%, missing 1",
    "harness: ple: escalate: at 35%",
    "harness: ple: escalate: refused read_file",
    "harness: ple: escalate: refused bash",
    "harness: ple: escalate: ended (new version)",
    "harness: ple: first-version: at 38%",
    "harness: ple: compaction: at 60%, first version: yes",
    "harness: ple: standstill: 70%, unchanged since 50%",
    "harness: ple: asks: 2 missing, 1 conclusions, 0 absent",
    "harness: ple: imagetext: /w/in/plan.png: 12 lines",
    "harness: ple: imagetext: /w/in/scan.png: failed: OSError: unreadable",
]
STEPS = [
    {"step_id": 1, "source": "user", "message": "Write the QX review for panel DP-2."},
    {
        "step_id": 2,
        "source": "agent",
        "tool_calls": [{"tool_call_id": "1", "function_name": "exec", "arguments": {"command": "cat /w/in/panel.txt"}}],
        "observation": {"results": [{"source_call_id": "1", "content": "Panel DP-2 rated 125.5 A"}]},
    },
    {
        "step_id": 3,
        "source": "agent",
        "tool_calls": [
            {"tool_call_id": "2", "function_name": "exec", "arguments": {"command": "cat /app/output/review.md"}}
        ],
        "observation": {"results": [{"source_call_id": "2", "content": "DP-9 under LIC-48213 at 341.7 kW"}]},
    },
    {"step_id": 4, "source": "user", "message": "review.md: not found in any project file: DP-9, LIC-48213"},
]
REVIEW = "Panel DP-2 and DP-9 at 125.5 A and 341.7 kW under LIC-48213."


def trial(run, name, log=LOG, steps=STEPS):
    folder = run / "attempt1" / "jobs" / "dev" / f"{name}__abc123"
    (folder / "agent").mkdir(parents=True)
    (folder / "agent" / "ple-harness.txt").write_text("\n".join(log))
    (folder / "agent" / "trajectory.json").write_text(json.dumps({"steps": steps}))
    files = folder / "deliverables" / "files"
    for path, text in {
        "app/output/review.md": REVIEW,
        "app/output/.helpers_cache/x.txt": "ZZ-999 at 777.7",
        "filesystem/build.py": "print('YY-123')",
    }.items():
        (files / path).parent.mkdir(parents=True, exist_ok=True)
        (files / path).write_text(text)
    (folder / "deliverables" / "capture.json").write_text(json.dumps({"files": ["app/output/review.md"]}))
    return folder


def run_of(path, names):
    path.mkdir(parents=True)
    tasks = [{"id": n, "score": 0.5, "trial": str(trial(path, n).relative_to(path))} for n in names]
    (path / "results.json").write_text(json.dumps({"model": "m", "tasks": tasks}))
    return path


def test_counts_come_from_the_log_and_the_delivered_files(tmp_path):
    [row] = load_run(run_of(tmp_path / "treat", ["pump-schedule"]), splits=SPLITS)
    assert (row.arm, row.task, row.first_version) == ("treat", "pump-schedule", 38)
    assert (row.reminders, row.standstill, row.escalations, row.refused) == (2, 1, 1, 2)
    assert (row.compacted_before, row.deferred) == (1, 1)
    assert row.asks == (2, 1, 0) and row.images == (1, 1)
    assert row.files == 1
    assert row.ids == (2, 3) and row.numbers == (1, 2) and row.quotes == (0, 0)


def test_outputs_of_commands_on_a_deliverable_are_not_sources(tmp_path):
    [row] = load_run(run_of(tmp_path / "r", ["pump-schedule"]), splits=SPLITS)
    assert row.ids[0] == 2  # DP-9 and LIC-48213 were only ever seen in the deliverable and in a harness note


def test_the_grader_files_are_never_read(tmp_path):
    run = run_of(tmp_path / "r", ["pump-schedule"])
    verifier = next(run.glob("attempt1/jobs/dev/*")) / "verifier"
    verifier.mkdir()
    (verifier / "log.txt").write_text("harness: ple: escalate: at 99%\nDP-9 LIC-48213 341.7")
    [row] = load_run(run, splits=SPLITS)
    assert row.escalations == 1 and row.ids == (2, 3)


def test_held_out_trials_are_not_opened(tmp_path):
    run = run_of(tmp_path / "r", ["pump-schedule", "quay-wall-check"])
    held = next(run.glob("attempt1/jobs/dev/quay-wall-check__*"))
    for name in ("ple-harness.txt", "trajectory.json"):
        (held / "agent" / name).unlink()
        (held / "agent" / name).mkdir()  # reading it would raise
    rows = load_run(run, splits=SPLITS)
    assert [r.held for r in rows] == [False, True]
    assert rows[1].first_version is None and rows[1].ids is None
    assert len(load_run(run, splits=SPLITS, final=False)) == 2


def test_a_log_without_the_new_lines_shows_unknowns(tmp_path):
    old = ["harness: ple: first-version: at 40%", "harness: ple: stagecompact: compute at 75541 tokens"]
    run = tmp_path / "old"
    run.mkdir()
    folder = trial(run, "pump-schedule", log=old)
    (run / "results.json").write_text(
        json.dumps({"tasks": [{"id": "pump-schedule", "trial": str(folder.relative_to(run))}]})
    )
    [row] = load_run(run, splits=SPLITS)
    assert row.compacted_before is None and row.asks is None


def test_render_summarises_each_arm(tmp_path):
    a = load_run(run_of(tmp_path / "control", ["pump-schedule"]), splits=SPLITS)
    b = load_run(run_of(tmp_path / "treat", ["pump-schedule", "quay-wall-check"]), splits=SPLITS)
    text = render([a, b])
    assert "| control | pump-schedule | 38% |" in text
    assert "| treat | quay-wall-check | held |" in text
    summary = [line for line in text.splitlines() if line.startswith("treat:")]
    assert summary == [
        (
            "treat: 1 trials read (1 held out); first version in 1, mean at 38%; compacted before it in 1;"
            " reminders 2, standstill notes 1, write-only 1 (2 refusals); unsourced IDs 2 of 3, quotations 0 of 0,"
            " numbers 1 of 2"
        )
    ]
