from eval.failures import (
    DELIVERED_ZERO,
    LABELS,
    NO_DELIVERABLE,
    NOT_MEASURED,
    SCORED,
    breakdown,
    counts,
    label,
    merged,
    opened_in_all,
    render,
)
from eval.report import TaskRow


def row(task, score, *, named=None, files=None, held=False, run="r1", grading=None):
    return TaskRow(
        run=run,
        task=task,
        score=score,
        status="ok",
        minutes=10.0,
        input=0,
        cached=0,
        output=0,
        cost_usd=0.0,
        failures=0,
        capacity=0,
        capped=False,
        files=files,
        named=named,
        held=held,
        grading=grading,
    )


def test_a_trial_that_scored_is_scored_whatever_it_left():
    assert label(row("pump-schedule", 0.4, named=True, files=2)) == SCORED
    assert label(row("pump-schedule", 0.1, named=False, files=0)) == SCORED


def test_a_zero_is_split_by_whether_the_named_deliverables_exist():
    assert label(row("pump-schedule", 0.0, named=False, files=3)) == NO_DELIVERABLE
    assert label(row("pump-schedule", 0.0, named=True, files=3)) == DELIVERED_ZERO


def test_a_zero_that_was_not_checked_goes_by_its_files():
    assert label(row("pump-schedule", 0.0, files=2)) == DELIVERED_ZERO
    assert label(row("pump-schedule", 0.0, files=0)) == NO_DELIVERABLE
    assert label(row("pump-schedule", 0.0)) == NO_DELIVERABLE  # the trial kept no record of its files


def test_an_unmeasured_task_and_a_held_out_task_get_their_own_answer():
    assert label(row("pump-schedule", None)) == NOT_MEASURED
    assert label(row("quay-wall-check", 0.3, held=True)) is None


def test_the_breakdown_lists_every_label_in_order_and_leaves_held_out_tasks_out():
    rows = [
        row("pump-schedule", 0.4, named=True),
        row("feeder-table", 0.0, named=False),
        row("duct-sizing", 0.0, named=False),
        row("quay-wall-check", 0.3, held=True),
    ]
    found = breakdown(rows)
    assert tuple(found) == LABELS
    assert found[SCORED] == ["pump-schedule"]
    assert found[NO_DELIVERABLE] == ["feeder-table", "duct-sizing"]
    assert found[DELIVERED_ZERO] == [] and found[NOT_MEASURED] == []


def test_the_text_gives_a_line_per_run_with_counts_and_the_tasks_under_each_label():
    first = [row("pump-schedule", 0.4, named=True), row("feeder-table", 0.0, named=False)]
    second = [row("pump-schedule", 0.0, named=True, run="r2"), row("feeder-table", None, run="r2")]
    text = render([first, second])
    assert "r1: 2 trials: 1 scored, 0 delivered and scored zero, 1 no deliverable, 0 not measured" in text
    assert "r2: 2 trials: 0 scored, 1 delivered and scored zero, 0 no deliverable, 1 not measured" in text
    assert "  no deliverable: feeder-table" in text
    assert "  scored: pump-schedule (0.400)" in text


def test_a_run_of_only_held_out_tasks_says_so():
    assert "r1: no open trials" in render([[row("quay-wall-check", 0.3, held=True)]])


def test_a_run_of_one_trial_is_counted_in_the_singular():
    assert render([[row("pump-schedule", 0.4, named=True)]]).startswith("r1: 1 trial: 1 scored")


# --- arms made of several runs ---


def test_a_later_run_replaces_an_earlier_one_task_by_task():
    first = [row("pump-schedule", 0.0, named=False), row("feeder-table", 0.2, named=True)]
    second = [row("pump-schedule", 0.5, named=True, run="r2"), row("duct-sizing", None, run="r2")]
    arm = merged([first, second])
    assert [(r.task, r.score) for r in arm] == [("pump-schedule", 0.5), ("feeder-table", 0.2), ("duct-sizing", None)]


def test_counts_cover_every_label_and_can_be_kept_to_some_tasks():
    rows = [
        row("pump-schedule", 0.4, named=True),
        row("feeder-table", 0.0, named=False),
        row("duct-sizing", None),
        row("quay-wall-check", 0.3, held=True),
    ]
    assert counts(rows) == {SCORED: 1, DELIVERED_ZERO: 0, NO_DELIVERABLE: 1, NOT_MEASURED: 1}
    assert counts(rows, {"pump-schedule", "duct-sizing"}) == {
        SCORED: 1,
        DELIVERED_ZERO: 0,
        NO_DELIVERABLE: 0,
        NOT_MEASURED: 1,
    }


def test_the_tasks_opened_in_every_arm_leave_out_held_out_and_missing_ones():
    first = [row("pump-schedule", 0.4), row("feeder-table", 0.0), row("quay-wall-check", 0.3, held=True)]
    second = [row("pump-schedule", 0.1), row("quay-wall-check", 0.2, held=True), row("duct-sizing", 0.0)]
    assert opened_in_all([first, second]) == {"pump-schedule"}


def test_the_text_splits_a_run_by_how_its_tasks_are_graded():
    rows = [
        row("pump-schedule", 0.4, named=True, grading="rubric"),
        row("feeder-table", 0.0, named=True, grading="checks"),
        row("duct-sizing", 0.0, named=False, grading="checks"),
        row("slab-check", None, grading="rubric"),
        row("quay-wall-check", 0.9, held=True),
    ]
    text = render([rows])
    rubric = "1 scored, 0 delivered and scored zero, 0 no deliverable, 1 not measured"
    checks = "0 scored, 1 delivered and scored zero, 1 no deliverable, 0 not measured"
    assert f"  graded by rubric: 2 trials: {rubric}; mean 0.400 over 1 measured" in text
    assert f"  graded by checks: 2 trials: {checks}; mean 0.000 over 2 measured" in text
    assert text.index("graded by rubric") < text.index("graded by checks")  # in the order first met


def test_a_run_that_does_not_know_how_its_tasks_are_graded_is_not_split():
    assert "graded by" not in render([[row("pump-schedule", 0.4, named=True)]])


def test_a_kind_with_nothing_measured_gives_no_mean():
    text = render([[row("slab-check", None, grading="rubric")]])
    assert "graded by rubric: 1 trial: 0 scored, 0 delivered and scored zero, 0 no deliverable, 1 not measured" in text
    assert "mean" not in text
