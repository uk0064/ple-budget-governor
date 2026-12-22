"""Score, cost and retries per task, for one or more eval runs.

Usage:
    uv run python -m eval.report [--final] [--tasks-dir DATASET/tasks] [--dev-set KIT/eval/dev_set.yaml] RUN_DIR [RUN_DIR ...]

A run directory is what eval/run.py writes: results.json, plus each trial's folder under attempt*/jobs/*/.
Only results.json, each trial's agent log and its deliverables/capture.json are read; the grader's files are
never opened. For a held-out task only results.json is read, unless `--final` is given.

With `--tasks-dir`, each task's instruction.md is read too (nothing else of the task), to say whether the
trial delivered the deliverables the instruction names. With `--dev-set`, the kit's list of dev tasks says how
each task is graded and which paths its grader reads: where it names files, they decide whether the trial
delivered, whatever else the instruction names.
"""

import argparse
import json
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

import yaml

from eval import stats
from ple import trace
from ple.manifest import extract
from ple.pricing import call_cost
from ple.retry import is_capacity

CAP_LINE = "ple: spend cap reached"
FAILED_LINE = "model call failed"
TOOLS_LINE = "ple: tools: "
TOOL_CALL = re.compile(r"^harness: ([A-Za-z_][\w.-]*) \{")
FIRST_VERSION = re.compile(r"ple: first-version: at (\d+)%")
VERSION = re.compile(r"ple: version: at (\d+)%")
STUB = re.compile(r"ple: stub: (\d+) (/.+)$")
REREADS = re.compile(r"ple: spend: .*re-read (\d+) times")
SPENT = re.compile(r"ple: spend: \$([0-9.]+) of \$([0-9.]+)")
WORKDIR = re.compile(r"^task sent: workdir (\S+?),")
TRIMMED = ("context: cut", "context: replaced")
EVENT = re.compile(r"ple: (" + "|".join(sorted(map(re.escape, trace.KINDS), key=len, reverse=True)) + r")(?::|$)")
TOP_TOOLS = 4
HELD = "held"


@dataclass(frozen=True)
class TaskRow:
    run: str
    task: str
    score: float | None
    status: str
    minutes: float | None
    input: int
    cached: int
    output: int
    cost_usd: float | None
    failures: int
    capacity: int
    capped: bool
    files: int | None = None  # files the trial delivered; None when the trial kept no record
    named: bool | None = None  # whether the trial left its deliverable; None when not checked
    grading: str | None = None  # how the dev set says the task is graded; None when it was not looked up
    first_version: int | None = None  # % of the budget used when every deliverable first existed
    versions: int | None = None  # times the deliverables changed, the first version included; None when not logged
    last_version: int | None = None  # % of the budget used when the deliverables last changed
    rereads: int | None = None  # calls that paid again for the prompt
    over_cap_usd: float | None = None  # US$ spent past the cap, by the trial's own count; None when not logged
    tools: tuple[tuple[str, int], ...] = ()  # tool calls by name, most used first
    events: tuple[tuple[str, int], ...] = ()  # times the harness stepped in, by kind
    held: bool = False  # a held-out task: nothing beyond results.json was read
    closure: str | None = None  # "closed" or "not closed", as the final message says; None when it says neither


CHECKS_GRADED = ("checks", "checks-judge")
_NOT_CLOSED = re.compile(r"(?m)^\W*Not closed:")
_CLOSED = re.compile(r"(?m)^\W*Closed:")


def _closure(folders: list[Path]) -> str | None:
    """What the trial's final message says of closure: "closed", "not closed", or None."""
    for folder in folders:
        try:
            text = (folder / "deliverables" / "final_message.md").read_text(errors="replace")
        except OSError:
            continue
        if _NOT_CLOSED.search(text):
            return "not closed"
        if _CLOSED.search(text):
            return "closed"
    return None


def default_splits() -> dict:
    return json.loads((Path(__file__).parent / "splits.json").read_text())


def _trial_folders(run: Path, task: dict) -> list[Path]:
    """A task's trial folders; `trial` is the folder relative to the run, as eval/run.py records it, or a bare
    folder name."""
    trial = task.get("trial")
    if trial and "/" in trial:
        return [run / trial]
    return sorted(run.glob(f"attempt*/jobs/*/{trial or str(task.get('id')) + '__*'}"))


def _agent_lines(folders: list[Path]) -> list[str]:
    lines = []
    for folder in folders:
        for log in sorted((folder / "agent").glob("*.txt")):
            lines += log.read_text(errors="replace").splitlines()
    return lines


def _delivered(folders: list[Path], lines: list[str] = ()) -> list[str] | None:
    """The files the trial delivered, from the record the evaluator keeps of them; None when it kept none. A
    placeholder the harness put at a graded path and the model never wrote over (it still has the size the log
    gives it) is not a delivered file."""
    stubs = {m.group(2).strip(): int(m.group(1)) for m in map(STUB.search, lines) if m}
    for folder in folders:
        try:
            capture = json.loads((folder / "deliverables" / "capture.json").read_text())
        except (OSError, ValueError):
            continue
        files = capture.get("files") if isinstance(capture, dict) else None
        if isinstance(files, list):
            return [str(name) for name in files]
        if isinstance(files, dict):
            return [
                str(name)
                for name, entry in files.items()
                if not (isinstance(entry, dict) and stubs.get("/" + str(name).lstrip("/")) == entry.get("bytes"))
            ]
    return None


def _dev_tasks(dev_set: Path | None) -> dict[str, dict]:
    """The kit's dev tasks by name, each with how it is graded and the paths its grader reads; empty without
    the kit's list."""
    if dev_set is None:
        return {}
    listed = yaml.safe_load(Path(dev_set).read_text()) or {}
    return {str(task.get("id")): task for task in listed.get("tasks") or [] if isinstance(task, dict)}


def _named(
    tasks_dir: Path | None, task: str, lines: list[str], files: list[str] | None, graded: list[str]
) -> bool | None:
    """Whether the trial left its deliverable.

    `graded` is the paths the task's grader reads, as the dev set lists them. Where it names files, one of
    them among the delivered files is enough: they are the places the grader looks, and it reads nothing else.
    Where it names only folders, or nothing, every deliverable the task's instruction names has to be among
    the delivered files; a folder counts when a file sits under it. None when that cannot be said: no record
    of the files, or, going by the instruction, no instruction, no working folder in the log, or no
    deliverable named."""
    if files is None:
        return None
    have = {"/" + name.lstrip("/") for name in files}  # the record leaves out a container path's leading slash
    if places := [path for path in graded if not path.endswith("/")]:
        return any(path in have for path in places)
    workdir = next((m.group(1) for m in map(WORKDIR.match, lines) if m), None)
    if tasks_dir is None or workdir is None:
        return None
    try:
        instruction = (Path(tasks_dir) / task / "instruction.md").read_text(errors="replace")
    except OSError:
        return None
    wanted = extract(instruction, workdir).deliverables
    if not wanted:
        return None
    return all(
        any(name.startswith(d.path.rstrip("/") + "/") for name in have) if d.kind == "dir" else d.path in have
        for d in wanted
    )


def _tools(lines: list[str]) -> tuple[tuple[str, int], ...]:
    """Tool calls by name: the trial's own closing count, or a count of its tool lines when it logged none."""
    counts: Counter = Counter()
    summary = [line for line in lines if TOOLS_LINE in line]
    if summary:
        for item in summary[-1].split(TOOLS_LINE, 1)[1].split():
            name, _, count = item.rpartition("=")
            if name and count.isdigit():
                counts[name] += int(count)
    else:
        counts.update(m.group(1) for m in map(TOOL_CALL.match, lines) if m)
    return tuple(sorted(counts.items(), key=lambda item: (-item[1], item[0])))


def _from_log(lines: list[str]) -> dict:
    first = [int(m.group(1)) for m in map(FIRST_VERSION.search, lines) if m]
    versions = [int(m.group(1)) for m in map(VERSION.search, lines) if m]
    spend = [int(m.group(1)) for m in map(REREADS.search, lines) if m]
    spent = [(float(m.group(1)), float(m.group(2))) for m in map(SPENT.search, lines) if m]
    events = Counter(m.group(1) for m in map(EVENT.search, lines) if m)
    failed = [line for line in lines if FAILED_LINE in line]
    return {
        "failures": len(failed),
        "capacity": sum(is_capacity(RuntimeError(line)) for line in failed),
        "capped": any(CAP_LINE in line for line in lines),
        "first_version": first[0] if first else None,
        # a first version with no version line is a trial that did not log its versions
        "versions": None if first and not versions else len(versions),
        "last_version": versions[-1] if versions else None,
        "rereads": spend[-1] if spend else sum(any(mark in line for mark in TRIMMED) for line in lines),
        "over_cap_usd": max(0.0, round(spent[-1][0] - spent[-1][1], 2)) if spent else None,
        "tools": _tools(lines),
        "events": tuple(sorted(events.items())),
    }


def load_run(
    path: Path,
    *,
    final: bool = False,
    splits: dict | None = None,
    tasks_dir: Path | None = None,
    dev_set: Path | None = None,
) -> list[TaskRow]:
    """One row per task. A held-out task's trial folder is not opened unless `final` is set, and neither is
    its instruction under `tasks_dir` nor its entry in `dev_set`."""
    path = Path(path)
    results = json.loads((path / "results.json").read_text())
    model = results.get("model") or ""
    splits = default_splits() if splits is None else splits
    held_out, known = set(splits.get("held_out") or []), set(splits.get("disciplines") or {})
    dev = _dev_tasks(dev_set)
    rows = []
    for task in results.get("tasks") or []:
        tokens = task.get("tokens") or {}
        used = {key: int(tokens.get(key) or 0) for key in ("input", "cache", "output")}
        try:
            cost = call_cost(model, used["input"], used["output"], used["cache"])
        except KeyError:
            cost = None
        # a task the splits file does not name is not opened either: it may be a held-out task spelled another way
        held = (str(task.get("id")) in held_out or str(task.get("id")) not in known) and not final
        if held:
            seen = {"failures": 0, "capacity": 0, "capped": False, "held": True}
        else:
            folders = _trial_folders(path, task)
            lines = _agent_lines(folders)
            files = _delivered(folders, lines)
            seen = {**_from_log(lines), "files": None if files is None else len(files)}
            listed = dev.get(str(task.get("id"))) or {}
            graded = [str(place) for place in listed.get("deliverables") or []]
            seen["named"] = _named(tasks_dir, str(task.get("id")), lines, files, graded)
            seen["grading"] = str(listed["grading"]) if listed.get("grading") else None
            seen["closure"] = _closure(folders)
        seconds = task.get("seconds")
        rows.append(
            TaskRow(
                run=path.name,
                task=str(task.get("id")),
                # the results file writes an unmeasured task as a score of 0.0 with `measured` false
                score=None if task.get("measured") is False else task.get("score"),
                status=str(task.get("status") or ""),
                minutes=seconds / 60 if isinstance(seconds, (int, float)) else None,
                input=used["input"],
                cached=used["cache"],
                output=used["output"],
                cost_usd=cost,
                **seen,
            )
        )
    return rows


def _num(value: float | None, spec: str) -> str:
    return "?" if value is None else format(value, spec)


def _minus(a: float | None, b: float | None) -> float | None:
    return None if a is None or b is None else a - b


def _line(cells: list[str]) -> str:
    return "| " + " | ".join(cells) + " |"


def _trial_cells(r: TaskRow) -> list[str]:
    """The cells that come from the trial's folder; a held-out task shows none of them."""
    if r.held:
        return [HELD] * 8
    return [
        str(r.failures),
        str(r.capacity),
        "yes" if r.capped else "no",
        "?" if r.files is None else str(r.files),
        "-" if r.first_version is None else f"{r.first_version}%",
        "?" if r.versions is None else "-" if r.last_version is None else f"{r.last_version}%",
        "?" if r.rereads is None else str(r.rereads),
        ", ".join(f"{name} {count}" for name, count in r.tools[:TOP_TOOLS]) or "-",
    ]


def _over_cap(over: list[float]) -> str:
    """How many trials ended past their spend cap, and by how much at most; "" when no trial logged its spend."""
    if not over:
        return ""
    most = f" (by at most US${max(over):.2f})" if max(over) > 0 else ""
    return f"over the cap {sum(o > 0 for o in over)} of {len(over)}{most}"


def _summary(rows: list[TaskRow], splits: dict) -> str:
    """One line of figures for a run. An unmeasured task counts as 0, as the official score counts it; what
    comes from trial folders is counted over the tasks that are not held out."""
    scores = {r.task: r.score or 0.0 for r in rows}
    unmeasured = sum(1 for r in rows if r.score is None)
    try:
        weighted = stats.weighted_mean(scores, splits.get("disciplines") or {})
    except KeyError:
        weighted = None
    zero = stats.zero_rate(scores)
    seen = [r for r in rows if not r.held]
    with_files = [r for r in seen if r.files]
    versioned = [r for r in seen if r.versions]  # trials that had a first version and logged each change
    checked = [r for r in seen if r.named is not None]
    held = len(rows) - len(seen)
    unknown = sum(1 for r in rows if r.held and r.task not in set(splits.get("held_out") or []))
    unopened = ", ".join(
        part
        for part in (
            f"{held - unknown} held out" if held - unknown else "",
            f"{unknown} not in the splits file, left unopened" if unknown else "",
        )
        if part
    )
    costs = [r.cost_usd for r in rows]
    total = None if None in costs else sum(c for c in costs if c is not None)
    ran = [r for r in rows if r.input or r.output]  # a task whose trial never started has no token counts
    seen_costs = [r.cost_usd for r in seen]
    seen_total = None if None in seen_costs else sum(c for c in seen_costs if c is not None)
    per_delivery = seen_total / len(with_files) if seen_total is not None and with_files else None
    events: Counter = Counter()
    for r in seen:
        events.update(dict(r.events))
    reported = [r for r in seen if r.closure]
    judged = [r for r in seen if r.grading in CHECKS_GRADED and r.score is not None and r.closure]
    closed = [r for r in judged if r.closure == "closed"]
    blocked = [r for r in judged if r.closure == "not closed"]
    parts = [
        f"plain mean {_num(stats.plain_mean(scores), '.3f')}"
        + (f" ({unmeasured} unmeasured, counted as 0)" if unmeasured else ""),
        f"hidden-mix mean {_num(weighted, '.3f')}",
        f"zero-score rate {_num(zero, '.0%')}",
        f"trials with files {len(with_files)} of {len(seen)}" + (f" ({unopened})" if unopened else ""),
        f"named deliverables delivered {sum(r.named for r in checked)} of {len(checked)}" if checked else "",
        f"frozen first version {sum(r.versions == 1 for r in versioned)} of {len(versioned)}" if versioned else "",
        f"cap hits {sum(r.capped for r in seen)} of {len(seen)}",
        _over_cap([r.over_cap_usd for r in seen if r.over_cap_usd is not None]),
        f"mean US${_num(total / len(ran) if total is not None and ran else None, '.2f')} per task"
        + (f" ({len(rows) - len(ran)} without token counts, left out)" if len(ran) < len(rows) else ""),
        f"US${_num(per_delivery, '.2f')} per trial with files",
        f"closed {sum(r.closure == 'closed' for r in reported)} of {len(reported)} trials that report closure"
        if reported
        else "",
        (
            f"checker false passes {sum(r.score < 1 for r in closed)} of {len(closed)} closed,"
            f" false blocks {sum(r.score >= 1 for r in blocked)} of {len(blocked)} not closed"
        )
        if judged
        else "",
    ]
    line = f"{rows[0].run}: " + ", ".join(part for part in parts if part)
    if events:
        line += "; events: " + ", ".join(f"{kind} {count}" for kind, count in sorted(events.items()))
    return line


def _paired(before: list[TaskRow], after: list[TaskRow]) -> str | None:
    """The paired difference over the tasks both runs measured. The means count an unmeasured task as 0; this
    line leaves it out and says so, because a difference against a score that does not exist is not one."""
    first, second = {r.task: r.score for r in before}, {r.task: r.score for r in after}
    found = stats.paired(
        {task: score for task, score in first.items() if score is not None},
        {task: score for task, score in second.items() if score is not None},
    )
    if found is None:
        return None
    left_out = sum(1 for task in first.keys() & second.keys() if first[task] is None or second[task] is None)
    return (
        f"paired: {found.tasks} tasks, mean {found.mean:+.3f}, median {found.median:+.3f},"
        f" improved {found.improved}, regressed {found.regressed},"
        f" 95% interval {found.low:+.3f} to {found.high:+.3f} ({after[0].run} − {before[0].run}"
        + (f"; {left_out} left out: unmeasured in one run" if left_out else "")
        + ")"
    )


def _spread(runs: list[list[TaskRow]]) -> str | None:
    """Run-to-run spread: each task's score range over the runs that measured it, for the tasks two or more
    runs measured."""
    scores: dict[str, list[float]] = {}
    for rows in runs:
        for r in rows:
            if r.score is not None:
                scores.setdefault(r.task, []).append(r.score)
    ranges = {task: max(s) - min(s) for task, s in scores.items() if len(s) >= 2}
    if not ranges:
        return None
    widest = max(ranges, key=lambda task: ranges[task])
    mean = sum(ranges.values()) / len(ranges)
    return (
        f"spread: {len(ranges)} tasks in two or more runs, mean range {mean:.3f},"
        f" widest {ranges[widest]:.3f} ({widest})"
    )


def render(runs: list[list[TaskRow]], *, splits: dict | None = None) -> str:
    """A Markdown table with one row per run and task, a total per run, and score and cost deltas between two
    runs; then one line of run figures per run and, for two runs, the paired comparison."""
    splits = default_splits() if splits is None else splits
    head = [
        "run",
        "task",
        "score",
        "status",
        "min",
        "input",
        "cached",
        "output",
        "US$",
        "failed calls",
        "capacity",
        "capped",
        "files",
        "1st ver.",
        "last ver.",
        "re-reads",
        "tools",
    ]
    blank = [""] * 8
    out = [_line(head), _line(["---"] * len(head))]
    for rows in runs:
        for r in rows:
            out.append(
                _line(
                    [
                        r.run,
                        r.task,
                        _num(r.score, ".3f"),
                        r.status,
                        _num(r.minutes, ".0f"),
                        f"{r.input:,}",
                        f"{r.cached:,}",
                        f"{r.output:,}",
                        _num(r.cost_usd, ".2f"),
                        *_trial_cells(r),
                    ]
                )
            )
        if rows:
            costs = [r.cost_usd for r in rows]
            total = None if None in costs else sum(c for c in costs if c is not None)
            mean = sum(r.score or 0.0 for r in rows) / len(rows)  # an unmeasured task counts as 0, as below
            cells = [f"**{rows[0].run}**", "total", _num(mean, ".3f"), "", "", "", "", "", _num(total, ".2f")]
            out.append(_line(cells + blank))
    if len(runs) == 2:
        before = {r.task: r for r in runs[0]}
        for r in runs[1]:
            if r.task in before:
                a = before[r.task]
                score, cost = _minus(r.score, a.score), _minus(r.cost_usd, a.cost_usd)
                cells = [f"{r.run} − {a.run}", r.task, _num(score, "+.3f"), "", "", "", "", "", _num(cost, "+.2f")]
                out.append(_line(cells + blank))
    notes = [_summary(rows, splits) for rows in runs if rows]
    if len(runs) == 2 and runs[0] and runs[1] and (block := _paired(runs[0], runs[1])):
        notes.append(block)
    if len(runs) >= 2 and (spread := _spread(runs)):
        notes.append(spread)
    return "\n".join(out + [""] + notes) if notes else "\n".join(out)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Score, cost and retries per task, for one or more eval runs.")
    parser.add_argument("runs", nargs="+", type=Path, help="run directories written by eval/run.py")
    parser.add_argument("--final", action="store_true", help="read the held-out tasks' trial folders too")
    parser.add_argument("--tasks-dir", type=Path, help="the dataset's tasks folder, to check the named deliverables")
    parser.add_argument("--dev-set", type=Path, help="the kit's eval/dev_set.yaml, for the paths each grader reads")
    args = parser.parse_args(argv)
    load = {"final": args.final, "tasks_dir": args.tasks_dir, "dev_set": args.dev_set}
    print(render([load_run(run, **load) for run in args.runs]))


if __name__ == "__main__":
    main()
