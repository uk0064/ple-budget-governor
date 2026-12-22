"""Why each trial of a run lost points, labelled by a cheap model from the trial's log and its score, with a
sample of the labels drawn for checking by hand.

Usage:
    PLE_LABEL_BASE_URL=... PLE_LABEL_API_KEY=... PLE_LABEL_MODEL=... \
        uv run python -m eval.labels [--final] [--sample 20] RUN_DIR

Any OpenAI-compatible endpoint serves. Only trials that scored below 1 are sent; held-out tasks are left out
unless `--final` is given. Each label goes to RUN_DIR/labels.json and the sample to RUN_DIR/labels-sample.md,
with a blank column for the hand check. A model call spends money: run it only when the run is worth labelling.
"""

import argparse
import asyncio
import json
import os
import random
import re
from pathlib import Path

from eval.report import _agent_lines, _trial_folders, default_splits, load_run

LABELS = (
    "wrong format or path",
    "timeout or early stop",
    "misread document",
    "wrong code clause",
    "unit or arithmetic error",
    "hard-constraint violation",
    "incomplete scope",
    "tool or environment error",
)
UNLABELLED = "unlabelled"
SAMPLE = 20
LOG_CHARS = 6000
MESSAGE_CHARS = 2000
SYSTEM = (
    "You label why an engineering agent's trial lost points. Answer with one JSON object and nothing else:"
    ' {"label": "<one of the labels>", "why": "<one sentence>"}. The labels: ' + "; ".join(LABELS) + "."
)
_OBJECT = re.compile(r"\{.*\}", re.DOTALL)


def _parsed(text: str) -> tuple[str, str]:
    """The label and reason a reply gives; an answer outside the eight labels is `unlabelled`."""
    match = _OBJECT.search(text or "")
    try:
        found = json.loads(match.group(0)) if match else {}
    except ValueError:
        found = {}
    label = found.get("label") if isinstance(found, dict) else None
    why = found.get("why") if isinstance(found, dict) and isinstance(found.get("why"), str) else ""
    return (label if label in LABELS else UNLABELLED), " ".join(why.split())[:300]


def _evidence(run: Path, task: dict, score: float) -> str:
    folders = _trial_folders(run, task)
    log = "\n".join(_agent_lines(folders))[-LOG_CHARS:]
    message = ""
    for folder in folders:
        path = folder / "deliverables" / "final_message.md"
        if path.exists():
            message = path.read_text(errors="replace")[:MESSAGE_CHARS]
    return (
        f"Task {task.get('id')}, score {score:.3f} of 1.\n\nFinal message:\n{message}\n\nEnd of the trial's log:\n{log}"
    )


async def label_run(
    run: Path,
    *,
    model: str,
    base_url: str,
    api_key: str,
    final: bool = False,
    splits: dict | None = None,
    sample: int = SAMPLE,
    seed: int = 0,
) -> list[dict]:
    """Labels each trial of `run` that scored below 1 and writes labels.json and labels-sample.md beside it."""
    import openai

    run = Path(run)
    splits = default_splits() if splits is None else splits
    tasks = {t.get("id"): t for t in json.loads((run / "results.json").read_text()).get("tasks") or []}
    client = openai.AsyncOpenAI(base_url=base_url, api_key=api_key)
    found = []
    for row in load_run(run, final=final, splits=splits):
        if row.held or row.score is None or row.score >= 1:
            continue
        reply = await client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": SYSTEM},
                {"role": "user", "content": _evidence(run, tasks[row.task], row.score)},
            ],
        )
        label, why = _parsed(reply.choices[0].message.content or "")
        found.append({"task": row.task, "score": row.score, "label": label, "why": why})
    (run / "labels.json").write_text(json.dumps(found, indent=2) + "\n")
    drawn = random.Random(seed).sample(found, min(sample, len(found)))
    lines = ["| task | label | why | right? |", "| --- | --- | --- | --- |"]
    lines += [f"| {r['task']} | {r['label']} | {r['why']} |  |" for r in sorted(drawn, key=lambda r: r["task"])]
    (run / "labels-sample.md").write_text("\n".join(lines) + "\n")
    return found


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("run", type=Path)
    parser.add_argument("--final", action="store_true", help="label held-out tasks too")
    parser.add_argument("--sample", type=int, default=SAMPLE, help="labels drawn for the hand check")
    args = parser.parse_args(argv)
    env = {name: os.environ.get(f"PLE_LABEL_{name.upper()}") for name in ("base_url", "api_key", "model")}
    missing = [f"PLE_LABEL_{name.upper()}" for name, value in env.items() if not value]
    if missing:
        raise SystemExit(f"set {', '.join(missing)}")
    found = asyncio.run(label_run(args.run, final=args.final, sample=args.sample, **env))
    counts = {label: sum(r["label"] == label for r in found) for label in (*LABELS, UNLABELLED)}
    for label, n in counts.items():
        if n:
            print(f"{n:3d}  {label}")


if __name__ == "__main__":
    main()
