import json

import pytest

from eval.report import load_run, main, render


def fake_run(path, *, model="google-cloud/gemini-3.8-flash", score=0.5, tokens=None, log=()):
    tokens = tokens or {"input": 1_000, "cache": 0, "output": 100}
    trial = path / "attempt1" / "jobs" / "dev" / "sample-task__abc123"
    (trial / "agent").mkdir(parents=True)
    (trial / "agent" / "ple-harness.txt").write_text("\n".join(log))
    trial_path = str(trial.relative_to(path))  # as eval/run.py records it: attempt1/jobs/dev/<trial>
    task = {"id": "sample-task", "score": score, "status": "completed", "seconds": 600, "trial": trial_path}
    (path / "results.json").write_text(json.dumps({"model": model, "tasks": [{**task, "tokens": tokens}]}))
    return path


KNOWN = {"disciplines": {"sample-task": "Civil"}}  # the splits that name fake_run's task


def test_report_prices_each_task_and_counts_retries(tmp_path):
    run = fake_run(
        tmp_path / "r1",
        score=0.162,
        tokens={"input": 14_755_925, "cache": 12_197_678, "output": 401_916},
        log=[
            "harness: model call failed (Error code: 429 RESOURCE_EXHAUSTED); again in 5s",
            "harness: model call failed (Error code: 500 internal); again in 15s",
            "harness: ple: spend cap reached: $2.48 of $2.75",
        ],
    )
    [row] = load_run(run, splits=KNOWN)
    assert row.cost_usd == pytest.approx(8.6814, abs=1e-4)
    assert (row.failures, row.capacity, row.capped) == (2, 1, True)


def test_report_compares_two_runs(tmp_path):
    a = fake_run(tmp_path / "a", score=0.162)
    b = fake_run(tmp_path / "b", score=0.300)
    assert "+0.138" in render([load_run(a, splits=KNOWN), load_run(b, splits=KNOWN)], splits=KNOWN)


def test_report_never_reads_verifier_files(tmp_path):
    run = fake_run(tmp_path / "r1")
    trial = next(run.glob("attempt1/jobs/dev/*"))
    (trial / "verifier").mkdir()
    (trial / "verifier" / "metrics.txt").write_text("harness: ple: spend cap reached: $9 of $10")
    [row] = load_run(run, splits=KNOWN)
    assert not row.held
    assert not row.capped


# --- run metrics ---

SPLITS = {
    "held_out": ["quay-wall-check"],
    "disciplines": {"pump-schedule": "Mechanical", "feeder-table": "Electrical", "quay-wall-check": "Civil"},
}


def run_of(path, tasks, model="google-cloud/gemini-3.8-flash"):
    """A run folder; each task is (name, score, log lines, files in capture.json or None for no capture): the
    files are a count, or the paths themselves. A
    score of None is a task the evaluator could not measure, written the way the official results file writes
    it: a score of 0.0, `measured` false, and no token counts."""
    listed = []
    for name, score, log, files in tasks:
        trial = path / "attempt1" / "jobs" / "dev" / f"{name}__abc123"
        (trial / "agent").mkdir(parents=True)
        (trial / "agent" / "ple-harness.txt").write_text("\n".join(log))
        if files is not None:
            (trial / "deliverables").mkdir()
            names = [f"/work/output/f{n}.csv" for n in range(files)] if isinstance(files, int) else files
            capture = {"files": {name: {"bytes": 10} for name in names}, "deleted": []}
            (trial / "deliverables" / "capture.json").write_text(json.dumps(capture))
        if score is None:
            ran = {"score": 0.0, "reward": None, "measured": False, "status": "evaluator: RuntimeError"}
            ran |= {"seconds": None, "tokens": None}
        else:
            tokens = {"input": 1_000_000, "cache": 0, "output": 0}
            ran = {"score": score, "reward": score, "measured": True, "status": "ok", "seconds": 600, "tokens": tokens}
        listed.append({"id": name} | ran | {"trial": str(trial.relative_to(path))})
    (path / "results.json").write_text(json.dumps({"model": model, "tasks": listed}))
    return path


TRACED = [
    'harness: bash {"command": "ls"}',
    "harness: ple: state: basis at 12% (budget)",
    "harness: ple: first-version: at 31%",
    "harness: ple: return: compute, QA",
    "harness: ple: tools: bash=83 read_file=4 write_file=3 calc=2 requirement=1",
    "harness: ple: spend: $2.48 of $2.75, 85 calls, uncached 708005, cached 3324957, output 138366, re-read 5 times (544004 tokens)",
]


def test_the_summary_reports_the_run_metrics(tmp_path):
    run = run_of(
        tmp_path / "r1",
        [
            ("pump-schedule", 0.6, TRACED, 2),
            ("feeder-table", 0.0, ["harness: ple: spend cap reached: $2.6 of $2.75"], 0),
        ],
    )
    text = render([load_run(run, splits=SPLITS)], splits=SPLITS)
    summary = [line for line in text.splitlines() if line.startswith("r1: ")]
    assert len(summary) == 1
    assert "plain mean 0.300" in summary[0]
    assert f"hidden-mix mean {(23 * 0.6 + 18 * 0.0) / 41:.3f}" in summary[0]
    assert "zero-score rate 50%" in summary[0]
    assert "trials with files 1 of 2" in summary[0]
    assert "cap hits 1 of 2" in summary[0]
    assert "mean US$1.50 per task" in summary[0]
    assert "US$3.00 per trial with files" in summary[0]
    assert "events: first-version 1, return 1, state 1" in summary[0]


def test_files_first_version_and_rereads_come_from_the_trial(tmp_path):
    run = run_of(tmp_path / "r1", [("pump-schedule", 0.6, TRACED, 2)])
    [row] = load_run(run, splits=SPLITS)
    assert (row.files, row.first_version, row.rereads) == (2, 31, 5)
    assert row.tools == (("bash", 83), ("read_file", 4), ("write_file", 3), ("calc", 2), ("requirement", 1))
    table = render([[row]], splits=SPLITS)
    assert "| 2 | 31% | ? | 5 | bash 83, read_file 4, write_file 3, calc 2 |" in table


def test_a_log_without_trace_lines_is_counted_from_tool_lines(tmp_path):
    log = ['harness: bash {"command": "ls"}'] * 3 + [
        'exec {"command": "ls"}',
        'harness: read_file {"path": "a"}',
        "harness: context: cut 2 old tool results",
        "harness: context: replaced 14 messages with notes",
        "harness: context: notes failed (out of time)",
    ]
    run = run_of(tmp_path / "r1", [("pump-schedule", 0.2, log, None)])
    [row] = load_run(run, splits=SPLITS)
    assert row.tools == (("bash", 3), ("read_file", 1))
    assert (row.files, row.first_version, row.rereads) == (None, None, 2)
    assert "| ? | - | - | 2 | bash 3, read_file 1 |" in render([[row]], splits=SPLITS)


def test_held_out_logs_are_not_opened(tmp_path):
    run = run_of(tmp_path / "r1", [("pump-schedule", 0.6, TRACED, 2), ("quay-wall-check", 0.4, TRACED, 3)])
    held = next(run.glob("attempt1/jobs/dev/quay-wall-check__*"))
    (held / "agent" / "ple-harness.txt").unlink()
    (held / "agent" / "ple-harness.txt").mkdir()  # reading it would raise
    (held / "deliverables" / "capture.json").unlink()
    (held / "deliverables" / "capture.json").mkdir()
    rows = load_run(run, splits=SPLITS)
    assert [r.held for r in rows] == [False, True]
    text = render([rows], splits=SPLITS)
    held_row = next(line for line in text.splitlines() if "| quay-wall-check |" in line)
    assert "| 0.400 |" in held_row
    assert held_row.endswith("| held | held | held | held | held | held | held |")
    assert "trials with files 1 of 1 (1 held out)" in text
    assert "plain mean 0.500" in text


def test_the_final_report_reads_held_out_trials(tmp_path):
    run = run_of(tmp_path / "r1", [("quay-wall-check", 0.4, TRACED, 3)])
    [row] = load_run(run, final=True, splits=SPLITS)
    assert (row.held, row.files, row.first_version) == (False, 3, 31)


def test_two_runs_get_a_paired_block(tmp_path):
    a = run_of(tmp_path / "a", [("pump-schedule", 0.1, [], 1), ("feeder-table", 0.5, [], 1)])
    b = run_of(tmp_path / "b", [("pump-schedule", 0.4, [], 1), ("feeder-table", 0.4, [], 1)])
    text = render([load_run(a, splits=SPLITS), load_run(b, splits=SPLITS)], splits=SPLITS)
    [block] = [line for line in text.splitlines() if line.startswith("paired: ")]
    assert block.startswith(
        "paired: 2 tasks, mean +0.100, median +0.100, improved 1, regressed 1, 95% interval -0.100 to +0.300"
    )


def test_an_unmeasured_task_counts_as_zero_in_the_means(tmp_path):
    run = run_of(tmp_path / "r1", [("pump-schedule", 0.6, [], 1), ("feeder-table", None, [], 0)])
    text = render([load_run(run, splits=SPLITS)], splits=SPLITS)
    assert "plain mean 0.300" in text
    assert "(1 unmeasured, counted as 0)" in text
    assert "| **r1** | total | 0.300 |" in text  # the table's total is the same mean
    assert "| r1 | feeder-table | ? | evaluator: RuntimeError |" in text


def test_the_mean_cost_leaves_out_a_task_that_never_ran(tmp_path):
    run = run_of(tmp_path / "r1", [("pump-schedule", 0.6, [], 1), ("feeder-table", None, [], 0)])
    text = render([load_run(run, splits=SPLITS)], splits=SPLITS)
    assert "mean US$1.50 per task (1 without token counts, left out)" in text


def test_a_difference_against_an_unmeasured_task_is_not_shown(tmp_path):
    a = run_of(tmp_path / "a", [("pump-schedule", 0.1, [], 1), ("feeder-table", 0.5, [], 1)])
    b = run_of(tmp_path / "b", [("pump-schedule", 0.4, [], 1), ("feeder-table", None, [], 0)])
    text = render([load_run(a, splits=SPLITS), load_run(b, splits=SPLITS)], splits=SPLITS)
    assert "| b − a | feeder-table | ? |" in text


def test_a_task_without_a_discipline_leaves_the_hidden_mix_mean_unknown(tmp_path):
    run = run_of(tmp_path / "r1", [("culvert-memo", 0.6, [], 1)])
    assert "hidden-mix mean ?" in render([load_run(run, splits=SPLITS)], splits=SPLITS)


def test_the_paired_line_says_how_many_tasks_it_leaves_out(tmp_path):
    a = run_of(tmp_path / "a", [("pump-schedule", 0.1, [], 1), ("feeder-table", 0.5, [], 1)])
    b = run_of(tmp_path / "b", [("pump-schedule", 0.4, [], 1), ("feeder-table", None, [], 0)])
    text = render([load_run(a, splits=SPLITS), load_run(b, splits=SPLITS)], splits=SPLITS)
    [block] = [line for line in text.splitlines() if line.startswith("paired: ")]
    assert block.startswith("paired: 1 tasks, mean +0.300")
    assert block.endswith("(b − a; 1 left out: unmeasured in one run)")


def test_a_task_the_splits_do_not_name_is_not_opened(tmp_path):
    """A task id the splits file does not know may be a held-out task under another spelling."""
    run = run_of(tmp_path / "r1", [("pump-schedule", 0.6, TRACED, 2), ("dev/quay-wall-check", 0.4, TRACED, 3)])
    odd = next(run.glob("attempt1/jobs/dev/dev/quay-wall-check__*"))
    (odd / "agent" / "ple-harness.txt").unlink()
    (odd / "agent" / "ple-harness.txt").mkdir()  # reading it would raise
    rows = load_run(run, splits=SPLITS)
    assert [r.held for r in rows] == [False, True]
    text = render([rows], splits=SPLITS)
    assert "trials with files 1 of 1 (1 not in the splits file, left unopened)" in text


def versions_log(*percents):
    """A trial log whose deliverables changed at each of `percents` of the budget, the first being the first version."""
    return [f"harness: ple: first-version: at {percents[0]}%"] + [f"harness: ple: version: at {p}%" for p in percents]


SPLITS_3 = {
    "held_out": [],
    "disciplines": {"pump-schedule": "Mechanical", "feeder-table": "Electrical", "quay-wall-check": "Civil"},
}


def test_versions_and_the_last_one_come_from_the_trial(tmp_path):
    tasks = [
        ("pump-schedule", 0.1, versions_log(20), 1),
        ("feeder-table", 0.5, versions_log(18, 46, 83), 1),
        ("quay-wall-check", 0.2, ["harness: ple: first-version: at 31%"], 1),  # a log from before versions were kept
    ]
    frozen, live, old = load_run(run_of(tmp_path / "r1", tasks), splits=SPLITS_3)
    assert (frozen.versions, frozen.last_version) == (1, 20)
    assert (live.versions, live.last_version) == (3, 83)
    assert (old.versions, old.last_version) == (None, None)
    table = render([[frozen, live, old]], splits=SPLITS_3)
    assert "| 1st ver. | last ver. | re-reads |" in table
    assert "| 1 | 20% | 20% | 0 |" in table
    assert "| 1 | 18% | 83% | 0 |" in table
    assert "| 1 | 31% | ? | 0 |" in table


def test_the_summary_counts_frozen_first_versions(tmp_path):
    tasks = [
        ("pump-schedule", 0.1, versions_log(20), 1),
        ("feeder-table", 0.5, versions_log(18, 46, 83), 1),
        ("quay-wall-check", 0.2, ["harness: ple: first-version: at 31%"], 1),
    ]
    text = render([load_run(run_of(tmp_path / "r1", tasks), splits=SPLITS_3)], splits=SPLITS_3)
    [summary] = [line for line in text.splitlines() if line.startswith("r1: ")]
    assert "trials with files 3 of 3, frozen first version 1 of 2, cap hits" in summary


def test_a_run_without_version_lines_reports_no_frozen_count(tmp_path):
    tasks = [
        ("pump-schedule", 0.1, ["harness: ple: first-version: at 31%"], 1),
        ("feeder-table", 0.0, ['harness: bash {"command": "ls"}'], 0),  # never had a first version
    ]
    rows = load_run(run_of(tmp_path / "r1", tasks), splits=SPLITS_3)
    assert [(r.versions, r.last_version) for r in rows] == [(None, None), (0, None)]
    text = render([rows], splits=SPLITS_3)
    assert "frozen first version" not in text
    assert "| 0 | - | - | 0 |" in text


def spend_log(spent, cap="2.75"):
    return [
        f"harness: ple: spend: ${spent} of ${cap}, 90 calls, uncached 1, cached 2, output 3, re-read 0 times (0 tokens)"
    ]


def test_the_summary_counts_trials_that_ended_over_the_cap(tmp_path):
    tasks = [
        ("pump-schedule", 0.1, spend_log("2.87"), 1),
        ("feeder-table", 0.5, spend_log("2.76"), 1),
        ("quay-wall-check", 0.2, spend_log("2.75"), 1),
    ]
    rows = load_run(run_of(tmp_path / "r1", tasks), splits=SPLITS_3)
    assert [r.over_cap_usd for r in rows] == [0.12, 0.01, 0.0]
    text = render([rows], splits=SPLITS_3)
    [summary] = [line for line in text.splitlines() if line.startswith("r1: ")]
    assert "over the cap 2 of 3 (by at most US$0.12)" in summary


def test_a_run_without_spend_lines_reports_nothing_about_the_cap(tmp_path):
    tasks = [("pump-schedule", 0.1, ["harness: ple: first-version: at 31%"], 1)]
    rows = load_run(run_of(tmp_path / "r1", tasks), splits=SPLITS_3)
    assert rows[0].over_cap_usd is None
    assert "over the cap" not in render([rows], splits=SPLITS_3)


# --- whether the deliverables a task names were delivered ---

SENT = "task sent: workdir /work, 21600 s left, 0 MCP server(s)"


def tasks_dir(path, instructions):
    for name, text in instructions.items():
        (path / name).mkdir(parents=True)
        (path / name / "instruction.md").write_text(text)
    return path


def named(tmp_path, instruction, files, log=(SENT,)):
    run = run_of(tmp_path / "r1", [("pump-schedule", 0.0, list(log), files)])
    [row] = load_run(run, splits=SPLITS, tasks_dir=tasks_dir(tmp_path / "tasks", {"pump-schedule": instruction}))
    return row.named


def test_a_named_file_that_was_delivered_counts_as_delivered(tmp_path):
    # the evaluator records a container path without its leading slash
    assert named(tmp_path, "Save the schedule as `output/schedule.csv`.", ["work/output/schedule.csv"]) is True


def test_helper_files_do_not_stand_in_for_the_named_file(tmp_path):
    files = ["work/make_schedule.py", "work/output/draft.csv"]
    assert named(tmp_path, "Save the schedule as `output/schedule.csv`.", files) is False


def test_every_named_file_has_to_be_there(tmp_path):
    files = ["work/calc.xlsx"]
    assert named(tmp_path, "Write `calc.xlsx` and `basis.md` to the job folder.", files) is False


def test_a_named_folder_counts_when_a_file_sits_under_it(tmp_path):
    text = "Write your deliverables to the `/work/output/` directory."
    assert named(tmp_path / "a", text, ["work/output/memo.docx"]) is True
    assert named(tmp_path / "b", text, ["work/outputs.txt", "work/make.py"]) is False


def test_a_trial_that_delivered_nothing_did_not_deliver_the_named_file(tmp_path):
    assert named(tmp_path, "Save the schedule as `output/schedule.csv`.", []) is False


def test_named_is_unknown_without_the_tasks_or_the_trial_record(tmp_path):
    text = "Save the schedule as `output/schedule.csv`."
    assert named(tmp_path / "a", text, None) is None  # the trial kept no record of its files
    assert named(tmp_path / "b", text, ["work/output/schedule.csv"], log=()) is None  # no working folder logged
    assert named(tmp_path / "c", "Check the pump schedule and report back.", ["work/a.csv"]) is None  # none named
    run = run_of(tmp_path / "r2", [("pump-schedule", 0.0, [SENT], ["work/output/schedule.csv"])])
    assert load_run(run, splits=SPLITS)[0].named is None  # no tasks folder given
    empty = tasks_dir(tmp_path / "none", {})
    assert load_run(run, splits=SPLITS, tasks_dir=empty)[0].named is None  # no instruction for the task


def test_a_held_out_task_is_not_checked_against_its_instruction(tmp_path):
    run = run_of(tmp_path / "r1", [("quay-wall-check", 0.4, [SENT], ["work/output/wall.csv"])])
    tasks = tasks_dir(tmp_path / "tasks", {"quay-wall-check": "Save the check as `output/wall.csv`."})
    [row] = load_run(run, splits=SPLITS, tasks_dir=tasks)
    assert row.held and row.named is None
    [row] = load_run(run, splits=SPLITS, tasks_dir=tasks, final=True)
    assert row.named is True


def test_the_summary_counts_trials_that_delivered_what_the_task_names(tmp_path):
    tasks = tasks_dir(
        tmp_path / "tasks",
        {"pump-schedule": "Save the schedule as `output/schedule.csv`.", "feeder-table": "Save it as `feeders.xlsx`."},
    )
    trials = [
        ("pump-schedule", 0.6, [SENT], ["work/output/schedule.csv"]),
        ("feeder-table", 0.0, [SENT], ["work/make_table.py"]),
    ]
    run = run_of(tmp_path / "r1", trials)
    assert "named deliverables delivered 1 of 2" in render(
        [load_run(run, splits=SPLITS, tasks_dir=tasks)], splits=SPLITS
    )
    assert "named deliverables" not in render([load_run(run, splits=SPLITS)], splits=SPLITS)


# --- the files the grader reads, from the kit's list of dev tasks ---


def dev_set(path, tasks):
    """A dev-set file as the kit writes it: each task is (name, how it is graded, the paths its grader reads)."""
    lines = ["tasks_repo: example/tasks", "tasks:"]
    for name, grading, deliverables in tasks:
        lines += [f"- id: {name}", f"  grading: {grading}", f"  deliverables: [{', '.join(deliverables)}]"]
    path.write_text("\n".join(lines) + "\n")
    return path


def graded(tmp_path, deliverables, files, instruction=None, grading="checks"):
    run = run_of(tmp_path / "r1", [("pump-schedule", 0.0, [SENT], files)])
    tasks = tasks_dir(tmp_path / "tasks", {"pump-schedule": instruction}) if instruction else None
    listed = dev_set(tmp_path / "dev_set.yaml", [("pump-schedule", grading, deliverables)])
    [row] = load_run(run, splits=SPLITS, tasks_dir=tasks, dev_set=listed)
    return row


def test_the_file_the_grader_reads_decides_where_the_dev_set_names_one(tmp_path):
    # the instruction names the script and the file the script produces; the grader reads the script alone
    text = "Write `output/build.py`; it must produce `output/plan.json`."
    assert named(tmp_path / "plain", text, ["work/output/build.py"]) is False
    assert graded(tmp_path / "listed", ["/work/output/build.py"], ["work/output/build.py"], text).named is True


def test_other_files_do_not_stand_in_for_the_file_the_grader_reads(tmp_path):
    text = "Save your notes as `output/notes.md`."
    assert graded(tmp_path, ["/work/output/pack.zip"], ["work/output/notes.md"], text).named is False


def test_one_of_the_places_the_grader_looks_is_enough(tmp_path):
    places = ["/work/output/pack.zip", "/work/work/output/pack.zip"]
    assert graded(tmp_path / "a", places, ["work/work/output/pack.zip"]).named is True
    assert graded(tmp_path / "b", places, ["work/output/pack.txt"]).named is False


def test_the_graders_file_needs_no_working_folder_in_the_log(tmp_path):
    run = run_of(tmp_path / "r1", [("pump-schedule", 0.0, [], ["work/output/pack.zip"])])
    listed = dev_set(tmp_path / "dev_set.yaml", [("pump-schedule", "checks", ["/work/output/pack.zip"])])
    assert load_run(run, splits=SPLITS, dev_set=listed)[0].named is True


def test_a_task_graded_on_whole_folders_goes_by_its_instruction(tmp_path):
    text = "Save the schedule as `output/schedule.csv`."
    folders = ["/work/", "/srv/output/"]
    assert graded(tmp_path / "a", folders, ["work/make.py"], text, "rubric").named is False
    assert graded(tmp_path / "b", folders, ["work/output/schedule.csv"], text, "rubric").named is True
    assert graded(tmp_path / "c", folders, ["work/make.py"], grading="rubric").named is None  # no instruction given


def test_a_task_the_dev_set_does_not_list_goes_by_its_instruction(tmp_path):
    run = run_of(tmp_path / "r1", [("pump-schedule", 0.0, [SENT], ["work/output/schedule.csv"])])
    tasks = tasks_dir(tmp_path / "tasks", {"pump-schedule": "Save the schedule as `output/schedule.csv`."})
    listed = dev_set(tmp_path / "dev_set.yaml", [("feeder-table", "checks", ["/work/feeders.xlsx"])])
    [row] = load_run(run, splits=SPLITS, tasks_dir=tasks, dev_set=listed)
    assert row.named is True and row.grading is None


def test_a_trial_without_a_record_of_its_files_is_not_judged_by_the_dev_set(tmp_path):
    assert graded(tmp_path, ["/work/output/pack.zip"], None).named is None


def test_a_row_carries_how_its_task_is_graded(tmp_path):
    assert graded(tmp_path / "a", ["/work/output/pack.zip"], [], grading="checks-judge").grading == "checks-judge"
    run = run_of(tmp_path / "r2", [("pump-schedule", 0.0, [SENT], [])])
    assert load_run(run, splits=SPLITS)[0].grading is None


def test_a_held_out_task_is_not_looked_up_in_the_dev_set(tmp_path):
    run = run_of(tmp_path / "r1", [("quay-wall-check", 0.4, [SENT], ["work/output/wall.csv"])])
    listed = dev_set(tmp_path / "dev_set.yaml", [("quay-wall-check", "checks", ["/work/output/wall.csv"])])
    [row] = load_run(run, splits=SPLITS, dev_set=listed)
    assert row.held and row.named is None and row.grading is None
    [row] = load_run(run, splits=SPLITS, dev_set=listed, final=True)
    assert row.named is True and row.grading == "checks"


def test_the_report_command_takes_the_dev_set(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr("eval.report.default_splits", lambda: SPLITS)
    run = run_of(tmp_path / "r1", [("pump-schedule", 0.0, [SENT], ["work/output/pack.zip"])])
    listed = dev_set(tmp_path / "dev_set.yaml", [("pump-schedule", "checks", ["/work/output/pack.zip"])])
    main(["--dev-set", str(listed), str(run)])
    assert "named deliverables delivered 1 of 1" in capsys.readouterr().out


def closure_run(tmp_path, said: dict[str, str], grading: dict[str, str], scores: dict[str, float]):
    run = run_of(tmp_path / "r1", [(name, scores[name], [], 1) for name in said])
    for name, text in said.items():
        (run / "attempt1" / "jobs" / "dev" / f"{name}__abc123" / "deliverables" / "final_message.md").write_text(text)
    dev = tmp_path / "dev.yaml"
    dev.write_text("tasks:\n" + "".join(f"- id: {n}\n  grading: {g}\n" for n, g in grading.items()))
    rows = load_run(run, splits=SPLITS, dev_set=dev)
    return rows, next(line for line in render([rows], splits=SPLITS).splitlines() if line.startswith("r1: "))


def test_false_passes_and_blocks_are_counted(tmp_path):
    said = {
        "pump-schedule": "Sized.\n\nClosed: every hard requirement passes its check.",
        "feeder-table": "Done.\n\nNot closed: R2 (drop) fails at F3.",
    }
    rows, summary = closure_run(
        tmp_path,
        said,
        {"pump-schedule": "checks", "feeder-table": "checks-judge"},
        {"pump-schedule": 0.5, "feeder-table": 1.0},
    )
    assert [r.closure for r in rows] == ["closed", "not closed"]
    assert "checker false passes 1 of 1 closed, false blocks 1 of 1 not closed" in summary


def test_a_rubric_task_is_not_counted_against_the_checker(tmp_path):
    said = {"pump-schedule": "Closed: every hard requirement passes its check.", "feeder-table": "No records."}
    _, summary = closure_run(
        tmp_path,
        said,
        {"pump-schedule": "rubric", "feeder-table": "checks"},
        {"pump-schedule": 0.5, "feeder-table": 1.0},
    )
    assert "false passes" not in summary


def test_a_placeholder_left_in_place_is_not_a_delivered_file(tmp_path):
    log = ["harness: ple: stub: 0 /work/output/r.csv", "harness: ple: stub: 3 /work/output/s.json"]
    run = run_of(tmp_path / "r1", [("pump-schedule", 0.0, log, 0)])
    capture = {"r.csv": 0, "s.json": 812, "notes.md": 40}
    files = {f"work/output/{name}": {"bytes": n, "mode": 420} for name, n in capture.items()}
    folder = run / "attempt1" / "jobs" / "dev" / "pump-schedule__abc123" / "deliverables"
    (folder / "capture.json").write_text(json.dumps({"files": files, "deleted": []}))
    (row,) = load_run(run, splits=SPLITS)
    assert row.files == 2  # the CSV still holds its placeholder; the JSON was written over


def test_closure_share_and_spread_are_reported(tmp_path):
    said = {
        "pump-schedule": "Sized.\n\nClosed: every hard requirement passes its check.",
        "feeder-table": "Done.\n\nNot closed: R2 (drop) fails at F3.",
    }
    _, summary = closure_run(
        tmp_path, said, {"pump-schedule": "rubric", "feeder-table": "rubric"}, dict.fromkeys(said, 0.5)
    )
    assert "closed 1 of 2 trials that report closure" in summary
    a = run_of(tmp_path / "a", [("pump-schedule", 0.1, [], 1), ("feeder-table", 0.5, [], 1)])
    b = run_of(tmp_path / "b", [("pump-schedule", 0.4, [], 1), ("feeder-table", 0.4, [], 1)])
    c = run_of(tmp_path / "c", [("pump-schedule", 0.2, [], 1)])
    runs = [load_run(p, splits=SPLITS) for p in (a, b, c)]
    [line] = [x for x in render(runs, splits=SPLITS).splitlines() if x.startswith("spread: ")]
    assert line == "spread: 2 tasks in two or more runs, mean range 0.200, widest 0.300 (pump-schedule)"
