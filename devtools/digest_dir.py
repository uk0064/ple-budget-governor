"""Digest a local folder with the intake's own code path and report what each file gave.

    uv run python devtools/digest_dir.py FOLDER [--query WORDS] [--refs NAME ...] [--memory-mb N]

Lists, copies, digests and indexes every file as a trial's intake would (the folder stands in for the task
container), then prints per file its format, parts, tables, scanned and OCR'd pages, seconds and error, and in all
the files, seconds and digest bytes; then the document register (which files are not current and why, what the
documents say about it) and the drawing references that do not close; and kb_refs for each NAME. Never commit its
output: it names project files.
"""

import argparse
import asyncio
import os
import posixpath
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from devtools.fake_eval.sandbox import LocalSandbox
from ple import documents, kb
from ple.manifest import Manifest
from ple.workers import Workers


class FolderSession:
    """The parts of a session intake uses, over a local folder."""

    def __init__(self, root: Path):
        self.sandbox = LocalSandbox(root)
        self.workdir = str(root)
        self.instruction = ""

    async def exec(self, command: str, timeout_sec: int = 120) -> dict:
        return await self.sandbox.exec(command, timeout_sec)

    async def read_file(self, path: str) -> bytes:
        import base64

        result = await self.sandbox.read_file(path)
        if not result.get("ok"):
            raise OSError(result.get("error"))
        return base64.b64decode(result["content_b64"])

    async def log(self, line: str) -> None:
        pass


async def main(folder: Path, query: str | None, memory_mb: int, refs: list[str] | None = None) -> int:
    session = FolderSession(folder)
    seconds: dict[str, float] = {}
    digest_one = kb._digest_one

    async def timed(session, state, workers, n, rel, path, size, seen):
        start = time.monotonic()
        try:
            return await digest_one(session, state, workers, n, rel, path, size, seen)
        finally:
            seconds[rel] = time.monotonic() - start

    kb._digest_one = timed
    kb.INTAKE_WAIT_SEC = kb.DIGEST_BUDGET_SEC + 60
    started = time.monotonic()
    register = await documents.scan(session, str(folder), [])
    await kb.intake(session, Manifest(str(folder), []), Workers(memory_mb=memory_mb), register=register)
    state = kb.state_for(session)
    if state is None:
        print("no index: intake failed or the kb switch is off")
        return 1
    if state.task is not None:
        await state.task
    total = time.monotonic() - started
    docs = {d.rel: d for d in state.index.docs()}
    print(f"{'file':70} {'format':6} {'parts':>5} {'tables':>6} {'scan':>4} {'ocr':>4} {'sec':>6}  error")
    for path, _ in sorted(state.files):
        rel = posixpath.relpath(path, state.root)
        d = docs.get(rel)
        why = state.failed.get(rel) or state.skipped.get(rel) or ""
        if rel in state.duplicates:
            why = f"same as {state.duplicates[rel]}"
        elif d is None and not why:
            why = "not read (format)"
        row = (d.format, d.parts, d.tables, d.scanned, d.ocr) if d else ("-", "", "", "", "")
        error = (d.error if d else "") or why
        print(
            f"{rel[-70:]:70} {row[0]:6} {row[1]:>5} {row[2]:>6} {row[3]:>4} {row[4]:>4} {seconds.get(rel, 0):6.1f}  {error[:80]}"
        )
    sizes = [os.path.getsize(p) for p in Path(state.store.root, "digests").glob("*.json")]
    print(
        f"\n{len(state.files)} files, {len(state.done)} digested, {len(state.failed)} failed, {len(state.skipped)}"
        f" skipped, {len(state.duplicates)} duplicates; {total:.1f} s; digests {sum(sizes) / 1e6:.1f} MB,"
        f" largest {max(sizes, default=0) / 1e6:.2f} MB"
    )
    print(kb.status_line(session))
    reasons = register.flag_reasons()
    print(f"\nregister: {len(register.docs)} files, {len(reasons)} not current")
    for rel, why in sorted(reasons.items()):
        print(f"- {rel}: " + "; ".join(why))
    if note := register.content_note(max_lines=60):
        print(f"\n{note}")
    if loose := kb.reconcile(session):
        print("\ndrawing references that do not close:\n" + "\n".join(f"- {line}" for line in loose))
    for name in refs or []:
        print(f"\nrefs {name}:")
        print(await kb.call(session, "kb_refs", {"name": name}))
    if query:
        print(f"\nsearch {query!r}:")
        print(await kb.call(session, "kb_search", {"query": query}))
    await kb.close(session)
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("folder", type=Path)
    parser.add_argument("--query")
    parser.add_argument("--refs", action="append", default=[], metavar="NAME")
    parser.add_argument("--memory-mb", type=int, default=2560)
    a = parser.parse_args()
    sys.exit(asyncio.run(main(a.folder.resolve(), a.query, a.memory_mb, a.refs)))
