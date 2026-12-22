"""Prints what the domain layer reads from each dev task: the document register note, the checklist and the
required names. Reads only each task's instruction and the names of its environment files.

    uv run python devtools/show_domain.py --tasks-dir ~/.cache/plebench/tasks/<sha>/tasks > /tmp/domain.txt

The output holds task text: keep it out of the repository.
"""

import argparse
import json
import os
import posixpath
from pathlib import Path

from ple import checklist, documents
from ple.manifest import extract as extract_manifest

SPLITS = Path(__file__).resolve().parent.parent / "eval" / "splits.json"
WORKDIR = "/workdir"


def _files(task: Path) -> tuple[Path | None, list[str]]:
    for name in ("filesystem", "files"):
        root = task / "environment" / name
        if root.is_dir():
            paths = []
            for folder, dirs, files in os.walk(root):
                dirs[:] = sorted(d for d in dirs if not d.startswith(".") and d not in ("__pycache__", "node_modules"))
                rel = Path(folder).relative_to(root)
                paths += [f"{WORKDIR}/{(rel / f).as_posix()}" for f in sorted(files) if not f.startswith(".")]
            return root, paths
    return None, []


def show(task: Path) -> str:
    instruction = (task / "instruction.md").read_text()
    manifest = extract_manifest(instruction, WORKDIR)
    deliverables = [d.path for d in manifest.deliverables]
    deliverables += [f"{d.path}:{m}" for d in manifest.deliverables for m in d.members]
    root, paths = _files(task)
    out = [f"=== {task.name}"]
    if root is None:
        out.append("(no environment files)")
    else:
        register = documents.build(WORKDIR, paths)
        flagged = register.flagged()
        changes = sum(d.change_doc for d in register.docs)
        out.append(f"--- register: {len(paths)} files, {len(flagged)} flagged, {changes} change documents")
        out.append(register.note() or "(nothing to note)")
        low = instruction.lower()
        for path, reason in sorted(flagged.items()):
            if posixpath.basename(path).lower() in low:
                out.append(f"!!! flagged but named in the instruction: {path} ({reason})")
    found = checklist.extract(instruction, deliverables)
    out.append(f"--- checklist: {len(found.items)} items, {found.more} more")
    out += [f"{i.id}. {i.text}" for i in found.items]
    out.append(f"--- names: {len(found.names)}")
    out += [f"{n.kind}: {n.name}  ({n.file or 'no file'})" for n in found.names]
    return "\n".join(out)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--tasks-dir", required=True, type=Path)
    args = parser.parse_args()
    held_out = set(json.loads(SPLITS.read_text())["held_out"])
    for task in sorted(p for p in args.tasks_dir.iterdir() if (p / "instruction.md").is_file()):
        if task.name not in held_out:
            print(show(task), end="\n\n")


if __name__ == "__main__":
    main()
