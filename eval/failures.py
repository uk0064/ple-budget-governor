"""What became of each trial of a run: it scored, it delivered and scored zero, it left no deliverable, or the
evaluator could not measure it.

Usage:
    uv run python -m eval.failures --tasks-dir DATASET/tasks --dev-set KIT/eval/dev_set.yaml [--final] RUN_DIR [RUN_DIR ...]

A trial has left its deliverable when the file its task's grader reads was delivered. The kit's list of dev
tasks (`--dev-set`) names that file for a task graded on one; for a task graded on whole folders, and without
the list, every file or folder the task's instruction names has to be there: scripts and drafts beside a
missing deliverable do not count. With neither, a trial is judged by whether it delivered any file at all. With
the list, each run is also split by how its tasks are graded. Held-out tasks are left out unless `--final` is
given.
"""

import argparse
from pathlib import Path

from eval.report import TaskRow, load_run

SCORED = "scored"
DELIVERED_ZERO = "delivered and scored zero"
NO_DELIVERABLE = "no deliverable"
NOT_MEASURED = "not measured"
LABELS = (SCORED, DELIVERED_ZERO, NO_DELIVERABLE, NOT_MEASURED)


def label(row: TaskRow) -> str | None:
    """Where a trial ended up; None for a held-out task that was not opened.

    A trial whose named deliverables were not checked goes by its files: one that kept no record of them counts
    as having delivered none."""
    if row.held:
        return None
    if row.score is None:
        return NOT_MEASURED
    if row.score > 0:
        return SCORED
    delivered = bool(row.files) if row.named is None else row.named
    return DELIVERED_ZERO if delivered else NO_DELIVERABLE


def breakdown(rows: list[TaskRow]) -> dict[str, list[str]]:
    """The tasks under each label, in the run's order; every label is a key, in the order of LABELS."""
    found: dict[str, list[str]] = {name: [] for name in LABELS}
    for row in rows:
        if (name := label(row)) is not None:
            found[name].append(row.task)
    return found


def merged(runs: list[list[TaskRow]]) -> list[TaskRow]:
    """Several runs as one arm: each task once, in the order first seen, with the last run's row for it."""
    rows: dict[str, TaskRow] = {}
    for run in runs:
        rows.update({row.task: row for row in run})
    return list(rows.values())


def counts(rows: list[TaskRow], tasks: set[str] | None = None) -> dict[str, int]:
    """How many trials fall under each label; with `tasks`, only those tasks are counted."""
    kept = rows if tasks is None else [row for row in rows if row.task in tasks]
    return {name: len(found) for name, found in breakdown(kept).items()}


def opened_in_all(arms: list[list[TaskRow]]) -> set[str]:
    """The tasks every arm has a trial for that was opened: a task one arm did not run cannot be compared."""
    opened = [{row.task for row in arm if not row.held} for arm in arms]
    return set.intersection(*opened) if opened else set()


def _by_grading(rows: list[TaskRow]) -> list[str]:
    """A line per way of grading, in the order first met: the trials under each label and the mean score of
    the measured ones. Nothing when no row says how its task is graded."""
    kinds: dict[str, list[TaskRow]] = {}
    for row in rows:
        if row.grading is not None and label(row) is not None:
            kinds.setdefault(row.grading, []).append(row)
    out = []
    for kind, found in kinds.items():
        split = counts(found)
        line = f"  graded by {kind}: {len(found)} trial{'' if len(found) == 1 else 's'}: "
        line += ", ".join(f"{split[name]} {name}" for name in LABELS)
        if scores := [row.score for row in found if row.score is not None]:
            line += f"; mean {sum(scores) / len(scores):.3f} over {len(scores)} measured"
        out.append(line)
    return out


def render(runs: list[list[TaskRow]]) -> str:
    """For each run, a line of counts, the tasks under each label (a scored task with its score), and the
    same counts by how the tasks are graded when the rows say."""
    out = []
    for rows in runs:
        if not rows:
            continue
        found = breakdown(rows)
        total = sum(len(tasks) for tasks in found.values())
        if not total:
            out.append(f"{rows[0].run}: no open trials")
            continue
        counts = ", ".join(f"{len(found[name])} {name}" for name in LABELS)
        out.append(f"{rows[0].run}: {total} trial{'' if total == 1 else 's'}: {counts}")
        scores = {row.task: row.score for row in rows}
        for name in LABELS:
            if found[name]:
                tasks = [f"{task} ({scores[task]:.3f})" if name == SCORED else task for task in found[name]]
                out.append(f"  {name}: " + ", ".join(tasks))
        out += _by_grading(rows)
    return "\n".join(out)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="What became of each trial of one or more eval runs.")
    parser.add_argument("runs", nargs="+", type=Path, help="run directories written by eval/run.py")
    parser.add_argument("--final", action="store_true", help="read the held-out tasks' trial folders too")
    parser.add_argument("--tasks-dir", type=Path, help="the dataset's tasks folder, to check the named deliverables")
    parser.add_argument("--dev-set", type=Path, help="the kit's eval/dev_set.yaml, for the paths each grader reads")
    args = parser.parse_args(argv)
    load = {"final": args.final, "tasks_dir": args.tasks_dir, "dev_set": args.dev_set}
    print(render([load_run(run, **load) for run in args.runs]))


if __name__ == "__main__":
    main()
