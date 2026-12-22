"""What the harness and the model did in each trial, for comparing two arms of one batch on behaviour rather
than on scores alone.

Usage:
    uv run python -m eval.behaviour [--final] RUN_DIR [RUN_DIR ...]

Per trial it reads the agent log (agent/*.txt), the transcript (agent/trajectory.json) and the delivered files
(deliverables/files); the grader's files are never opened, and a held-out task's trial folder is not opened
unless `--final` is given. The counts come from the log: when the first version was written, compactions
before it, reminders and standstill notes, write-only turns and their refusals, the ask review, image reads.
A log written before a count's line existed shows `?` for it.

The source check runs the harness's matcher (ple.provenance) on every delivered text file against what the
trial saw: the instruction and every tool output in the transcript, except the outputs of commands that name
a delivered file. The trial folder keeps no project files, so a value the model computed counts as unsourced
in both arms alike; compare arms, not absolute counts.
"""

import argparse
import io
import json
import re
import zipfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from eval.report import _trial_folders, default_splits
from ple import provenance

FIRST_VERSION = re.compile(r"ple: first-version: at (\d+)%")
COMPACTION = re.compile(r"ple: compaction: at \d+%, first version: (yes|no)")
ASKS = re.compile(r"ple: asks: (\d+) missing, (\d+) conclusions, (\d+) absent")
IMAGE = re.compile(r"ple: imagetext: .+: (\d+ lines|failed)")
OLD_COMPACTION = ("ple: stagecompact:", "ple: notes:")  # a compaction logged before its own line existed
TEXT_SUFFIXES = {".md", ".txt", ".csv", ".json", ".html", ".htm", ".xml", ".yaml", ".yml", ".tex", ".rst", ".docx"}
SCRIPT_SUFFIXES = {".py", ".sh", ".js", ".ts", ".r", ".sql", ".log"}
MAX_BYTES = 2_000_000
_DOCX_TEXT = re.compile(r"<w:t[^>]*>([^<]*)</w:t>|</w:p>")


@dataclass
class Behaviour:
    arm: str
    task: str
    held: bool = False
    first_version: int | None = None  # percent of the budget
    compacted_before: int | None = None  # compactions before the first version; None when the log cannot say
    deferred: int = 0
    reminders: int = 0
    standstill: int = 0
    escalations: int = 0
    refused: int = 0
    asks: tuple[int, int, int] | None = None  # missing, conclusions, absent
    images: tuple[int, int] = (0, 0)  # read, failed
    files: int = 0  # delivered text files checked
    ids: tuple[int, int] | None = None  # unsourced, all
    quotes: tuple[int, int] | None = None
    numbers: tuple[int, int] | None = None


def _log(folder: Path) -> list[str]:
    lines = []
    for log in sorted((folder / "agent").glob("*.txt")):
        lines += log.read_text(errors="replace").splitlines()
    return lines


def _counts(row: Behaviour, lines: list[str]) -> None:
    text = "\n".join(lines)
    if m := FIRST_VERSION.search(text):
        row.first_version = int(m.group(1))
    marks = COMPACTION.findall(text)
    old = any(mark in text for mark in OLD_COMPACTION)
    row.compacted_before = marks.count("no") if marks or not old else None
    row.deferred = text.count("ple: compaction: deferred")
    row.reminders = text.count("ple: first-version-late:")
    row.standstill = text.count("ple: standstill:")
    row.escalations = len(re.findall(r"ple: escalate: at ", text))
    row.refused = text.count("ple: escalate: refused")
    asked = ASKS.findall(text)
    totals = [sum(int(a[i]) for a in asked) for i in range(3)]
    row.asks = (totals[0], totals[1], totals[2]) if asked else None
    images = IMAGE.findall(text)
    row.images = (sum(1 for i in images if i != "failed"), sum(1 for i in images if i == "failed"))


def _delivered_texts(folder: Path) -> dict[str, str]:
    """The delivered text files, by their path in the container: not hidden, not a script, not too large."""
    root = folder / "deliverables" / "files"
    texts = {}
    for path in sorted(p for p in root.rglob("*") if p.is_file()) if root.is_dir() else []:
        rel = PurePosixPath(path.relative_to(root).as_posix())
        suffix = rel.suffix.lower()
        if any(part.startswith(".") for part in rel.parts) or suffix in SCRIPT_SUFFIXES:
            continue
        if suffix not in TEXT_SUFFIXES or path.stat().st_size > MAX_BYTES:
            continue
        data = path.read_bytes()
        texts["/" + str(rel)] = _docx_text(data) if suffix == ".docx" else data.decode("utf-8", "replace")
    return texts


def _docx_text(data: bytes) -> str:
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            xml = z.read("word/document.xml").decode("utf-8", "replace")
    except (KeyError, OSError, zipfile.BadZipFile):
        return ""
    return "".join(m.group(1) if m.group(1) is not None else "\n" for m in _DOCX_TEXT.finditer(xml))


def _sources(folder: Path, delivered: dict[str, str]) -> dict[str, str]:
    """What the trial saw: the instruction and the tool outputs, less those of commands that name a delivered
    file (they show the model's own words back to it) and less the harness's later notes."""
    try:
        steps = json.loads((folder / "agent" / "trajectory.json").read_text()).get("steps") or []
    except (OSError, ValueError, AttributeError):
        return {}
    names = {p for path in delivered for p in (path.lstrip("/"), PurePosixPath(path).name)}
    sources, users = {}, 0
    for step in steps:
        if step.get("source") == "user":
            users += 1
            if users == 1:
                sources["instruction"] = str(step.get("message") or "")
            continue
        calls = {str(c.get("tool_call_id")): json.dumps(c.get("arguments")) for c in step.get("tool_calls") or []}
        for result in (step.get("observation") or {}).get("results") or []:
            call = calls.get(str(result.get("source_call_id")), "")
            if any(name in call for name in names):
                continue
            sources[f"step {step.get('step_id')}/{result.get('source_call_id')}"] = str(result.get("content") or "")
    return sources


def _source_check(row: Behaviour, folder: Path) -> None:
    delivered = _delivered_texts(folder)
    corpus = provenance.Corpus(_sources(folder, delivered), 0)
    ids = quotes = numbers = (0, 0)
    for text in delivered.values():
        found = provenance.claims(text[: provenance.TEXT_CHARS])
        missing = provenance.unsourced(found, corpus)
        ids = (ids[0] + len(missing.ids), ids[1] + len(found.ids))
        quotes = (quotes[0] + len(missing.quotes), quotes[1] + len(found.quotes))
        numbers = (numbers[0] + len(missing.numbers), numbers[1] + len(found.numbers))
    row.files, row.ids, row.quotes, row.numbers = len(delivered), ids, quotes, numbers


def load_run(path: Path, *, final: bool = False, splits: dict | None = None) -> list[Behaviour]:
    """One row per task of the run; a held-out task, or one the splits file does not name, is not opened
    unless `final` is set."""
    path = Path(path)
    results = json.loads((path / "results.json").read_text())
    splits = default_splits() if splits is None else splits
    held_out, known = set(splits.get("held_out") or []), set(splits.get("disciplines") or {})
    rows = []
    for task in results.get("tasks") or []:
        name = str(task.get("id"))
        row = Behaviour(arm=path.name, task=name, held=(name in held_out or name not in known) and not final)
        rows.append(row)
        if row.held:
            continue
        for folder in _trial_folders(path, task)[:1]:
            _counts(row, _log(folder))
            _source_check(row, folder)
    return rows


def _pair(value: tuple[int, int] | None) -> str:
    return "?" if value is None else f"{value[0]}/{value[1]}"


def _row(r: Behaviour) -> str:
    if r.held:
        return f"| {r.arm} | {r.task} | held |" + " |" * 9
    cells = [
        r.arm,
        r.task,
        "-" if r.first_version is None else f"{r.first_version}%",
        "?" if r.compacted_before is None else str(r.compacted_before),
        f"{r.reminders}/{r.standstill}",
        f"{r.escalations}/{r.refused}",
        "?" if r.asks is None else "/".join(map(str, r.asks)),
        f"{r.images[0]}/{r.images[1]}",
        _pair(r.ids),
        _pair(r.quotes),
        _pair(r.numbers),
    ]
    return "| " + " | ".join(cells) + " |"


def _sum(rows: list[Behaviour], key: str) -> tuple[int, int]:
    pairs = [getattr(r, key) for r in rows if getattr(r, key) is not None]
    return sum(p[0] for p in pairs), sum(p[1] for p in pairs)


def _summary(arm: str, rows: list[Behaviour]) -> str:
    seen = [r for r in rows if not r.held]
    held = len(rows) - len(seen)
    first = [r.first_version for r in seen if r.first_version is not None]
    mean = f", mean at {round(sum(first) / len(first))}%" if first else ""
    known = [r.compacted_before for r in seen if r.compacted_before is not None]
    before = f"{sum(1 for c in known if c)}" + (f" of {len(known)} known" if len(known) < len(seen) else "")
    ids, quotes, numbers = _sum(seen, "ids"), _sum(seen, "quotes"), _sum(seen, "numbers")
    return (
        f"{arm}: {len(seen)} trials read" + (f" ({held} held out)" if held else "") + f"; first version in"
        f" {len(first)}{mean}; compacted before it in {before}; reminders {sum(r.reminders for r in seen)},"
        f" standstill notes {sum(r.standstill for r in seen)}, write-only {sum(r.escalations for r in seen)}"
        f" ({sum(r.refused for r in seen)} refusals); unsourced IDs {ids[0]} of {ids[1]}, quotations"
        f" {quotes[0]} of {quotes[1]}, numbers {numbers[0]} of {numbers[1]}"
    )


def render(runs: list[list[Behaviour]]) -> str:
    head = (
        "| arm | task | first version | compactions before it | reminders/standstill | write-only/refused"
        " | asks missing/conclusions/absent | images read/failed | unsourced IDs | unsourced quotations"
        " | unsourced numbers |"
    )
    lines = [head, "|" + "---|" * 11]
    lines += [_row(r) for rows in runs for r in rows]
    lines.append("")
    lines += [_summary(rows[0].arm, rows) for rows in runs if rows]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Behaviour counts per trial, for one or more eval runs.")
    parser.add_argument("runs", nargs="+", type=Path, help="run directories written by eval/run.py")
    parser.add_argument("--final", action="store_true", help="read the held-out tasks' trial folders too")
    args = parser.parse_args(argv)
    print(render([load_run(run, final=args.final) for run in args.runs]))


if __name__ == "__main__":
    main()
