"""Tier 1: the deliverable paths, superseded documents and hard requirements a run's trials logged, scored
against labels made by hand from each task's instruction and project files.

Usage:
    uv run python -m eval.tier1 --labels eval/tier1-labels.json [--final] RUN_DIR

The labels file maps each task to {"paths": [...], "superseded": [...], "hard": [{"limit": "<= 3 %",
"words": ["voltage", "drop"]}, ...]}. It holds what the tasks say, so it stays out of git (see .gitignore)
and never reaches the harness, its prompts or its skills. A labelled hard requirement is found when a logged
hard record states the same limit and its text holds every one of the label's words. Held-out tasks are left
out unless `--final` is given.
"""

import argparse
import json
from pathlib import Path

from eval.report import _agent_lines, _trial_folders, default_splits, load_run
from ple.limits import parse_limit, same_limit
from ple.units import UnitError

LABELS = Path(__file__).with_name("tier1-labels.json")


def _entries(lines: list[str], kind: str) -> list[dict]:
    """The JSON entries of the trial's `ple: <kind>: {...}` lines."""
    mark, found = f"ple: {kind}: ", []
    for line in lines:
        _, sep, tail = line.partition(mark)
        if not sep or not tail.startswith("{"):
            continue
        try:
            entry = json.loads(tail)
        except ValueError:
            continue
        if isinstance(entry, dict):
            found.append(entry)
    return found


def _share(found: int, of: int) -> float | None:
    return found / of if of else None


def _same(a: str, b: str) -> bool:
    try:
        return same_limit(parse_limit(a), parse_limit(b))
    except (ValueError, UnitError, ArithmeticError):
        return " ".join(a.split()) == " ".join(b.split())


def _hard_found(label: dict, records: list[dict]) -> bool:
    words = [w.lower() for w in label.get("words") or []]
    return any(
        r.get("kind") == "hard"
        and _same(str(r.get("limit") or ""), str(label.get("limit") or ""))
        and all(w in str(r.get("text") or "").lower() for w in words)
        for r in records
    )


def score(run: Path, labels: dict, *, final: bool = False, splits: dict | None = None) -> list[dict]:
    """One row per labelled task the run measured: the share of labelled paths, superseded documents and hard
    requirements the trial's records found, and how many logged paths the labels do not name."""
    run = Path(run)
    splits = default_splits() if splits is None else splits
    tasks = {t.get("id"): t for t in json.loads((run / "results.json").read_text()).get("tasks") or []}
    rows = []
    for row in load_run(run, final=final, splits=splits):
        label = labels.get(row.task)
        if row.held or label is None:
            continue
        lines = _agent_lines(_trial_folders(run, tasks[row.task]))
        paths = {e.get("path") for e in _entries(lines, "manifest") if e.get("path")}
        flagged = {e.get("path") for e in _entries(lines, "flagged") if e.get("path")}
        records = _entries(lines, "record")
        want_paths, want_old, want_hard = (
            set(label.get("paths") or []),
            set(label.get("superseded") or []),
            label.get("hard") or [],
        )
        rows.append(
            {
                "task": row.task,
                "paths_found": _share(len(paths & want_paths), len(want_paths)),
                "paths_extra": len(paths - want_paths),
                "superseded_found": _share(len(flagged & want_old), len(want_old)),
                "hard_found": _share(sum(_hard_found(h, records) for h in want_hard), len(want_hard)),
            }
        )
    return rows


def _mean(rows: list[dict], key: str) -> str:
    values = [r[key] for r in rows if r[key] is not None]
    return f"{sum(values) / len(values):.2f}" if values else "-"


def render(rows: list[dict]) -> str:
    """A table of the rows and a line of means."""
    out = ["| task | paths | extra paths | superseded | hard requirements |", "| --- | --- | --- | --- | --- |"]
    for r in rows:
        cells = [r["task"], *(_cell(r[k]) for k in ("paths_found",)), str(r["paths_extra"])]
        cells += [_cell(r["superseded_found"]), _cell(r["hard_found"])]
        out.append("| " + " | ".join(cells) + " |")
    out.append(
        f"mean: paths {_mean(rows, 'paths_found')}, superseded {_mean(rows, 'superseded_found')},"
        f" hard requirements {_mean(rows, 'hard_found')} over {len(rows)} task{'s' if len(rows) != 1 else ''}"
    )
    return "\n".join(out)


def _cell(value: float | None) -> str:
    return "-" if value is None else f"{value:.2f}"


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("run", type=Path)
    parser.add_argument("--labels", type=Path, default=LABELS)
    parser.add_argument("--final", action="store_true", help="score held-out tasks too")
    args = parser.parse_args(argv)
    print(render(score(args.run, json.loads(args.labels.read_text()), final=args.final)))


if __name__ == "__main__":
    main()
