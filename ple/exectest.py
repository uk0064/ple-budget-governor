"""Executable deliverables run with the command the instruction states, in a copy of their folder.

When the instruction says how a deliverable is run (`python3 solve.py`, `bash run.sh`), the harness runs that
command before the model finishes, in a fresh copy under /tmp of the folder the command's path starts from. A
file deliverable the run writes to by its full path is put back as it was delivered, and named. A run that
exits with an error is reported with the end of its output; a clean run says nothing. Each version of a
deliverable is run once.
"""

import posixpath
import re
import shlex
import sys
import weakref
from typing import Any

import taskbridge
from ple import trace
from ple.container import probe
from ple.switches import enabled

TIMEOUT_SEC = 120
OUTPUT_CHARS = 600
MOST_KB = 200_000  # a folder larger than this is not copied
_SPAN = re.compile(r"`([^`\n]{3,200})`")
_RUNNER = re.compile(r"(?:python3?|bash|sh|node|Rscript|julia)\s+\S|\./\S+\.(?:py|sh|R|jl|js)\b")
_EXIT = re.compile(r"ple-exit:(\d+)\s*$")
_CHANGED = re.compile(r"^ple-changed:(.*)$", re.MULTILINE)

_seen: "weakref.WeakKeyDictionary[Any, dict]" = weakref.WeakKeyDictionary()


def _base(word: str, path: str, workdir: str) -> str | None:
    """The folder `word`, a path in a command, starts from when it names the deliverable `path`; None when it
    does not name it."""
    if word.startswith("/"):
        return (workdir or posixpath.dirname(path)) if word == path else None
    while word.startswith("./"):
        word = word[2:]
    if not word or not (path == word or path.endswith("/" + word)):
        return None
    return path[: len(path) - len(word)].rstrip("/") or ("/" if path.startswith("/") else ".")


def commands(instruction: str, deliverables: list[str], workdir: str = "") -> list[tuple[str, str, str]]:
    """`(command, deliverable, folder)` for each backquoted command in the instruction that runs a named
    deliverable, with the folder the command's path to it starts from."""
    found: list[tuple[str, str, str]] = []
    for span in _SPAN.findall(instruction or ""):
        command = span.strip()
        if not _RUNNER.match(command):
            continue
        hit = next(
            (
                (command, path, base)
                for word in command.split()
                for path in deliverables
                if (base := _base(word, path, workdir)) is not None
            ),
            None,
        )
        if hit is not None and hit not in found:
            found.append(hit)
    return found


async def findings(session, instruction: str, deliverables: list[str]) -> list[str]:
    """One line for each stated command that fails on the current version of its deliverable."""
    if not enabled("exectest"):
        return []
    seen = _seen.setdefault(session, {})
    out = []
    for command, path, base in commands(instruction, deliverables, getattr(session, "workdir", "") or ""):
        info = await probe(session, path)
        if info.kind != "file":
            continue
        key = (command, path, info.size, info.mtime)
        if key not in seen:
            seen[key] = await _run(session, command, base, deliverables)
        if seen[key]:
            out.append(seen[key])
    return out


async def _run(session, command: str, folder: str, deliverables: list[str]) -> str | None:
    """Runs `command` in a copy of `folder`; every file deliverable is kept aside first and put back after the run
    if the run changed it."""
    q = shlex.quote(folder)
    files = " ".join(shlex.quote(p) for p in deliverables) or "''"
    script = (
        f'[ "$(du -sk {q} | cut -f1)" -le {MOST_KB} ] || {{ echo "ple-exit:skip"; exit 0; }};'
        f' t=; command -v timeout >/dev/null 2>&1 && t="timeout {TIMEOUT_SEC}";'
        ' if command -v cmp >/dev/null 2>&1; then same() { cmp -s "$1" "$2"; };'
        ' else same() { [ "$(cksum < "$1")" = "$(cksum < "$2")" ]; }; fi;'
        " w=$(pwd); d=$(mktemp -d /tmp/ple-exec.XXXXXX) || exit 0; k=$(mktemp -d /tmp/ple-keep.XXXXXX) || exit 0;"
        f' i=0; for f in {files}; do i=$((i+1)); [ -f "$f" ] && cp -p "$f" "$k/$i"; done;'
        f' cp -R {q}/. "$d"/ && cd "$d" && $t sh -c {shlex.quote(command)} > "$k/out" 2>&1 < /dev/null; s=$?;'
        f' tail -c {OUTPUT_CHARS} "$k/out"; cd "$w"; rm -rf "$d"; echo;'
        f' i=0; for f in {files}; do i=$((i+1)); if [ -f "$k/$i" ]; then'
        ' same "$k/$i" "$f" 2>/dev/null || { cp -p "$k/$i" "$f"; echo "ple-changed:$f"; };'
        ' elif [ -f "$f" ]; then rm -f "$f"; echo "ple-changed:$f"; fi; done;'
        ' rm -rf "$k"; echo "ple-exit:$s"'
    )
    try:
        result = await session.exec(script, TIMEOUT_SEC + 30)
    except taskbridge.Cancelled:
        raise
    except Exception as exc:  # noqa: BLE001 - a run that cannot start says nothing
        print(f"ple: test run skipped: {type(exc).__name__}: {exc}", file=sys.stderr, flush=True)
        return None
    output = str(result.get("output") or "").rstrip()
    match = _EXIT.search(output)
    if match is None:
        return None
    changed = _CHANGED.findall(output[: match.start()])
    lines = [f"`{command}` rewrote {path} (the delivered file was put back)" for path in changed]
    if match.group(1) != "0":
        tail = _CHANGED.sub("", output[: match.start()]).strip()
        lines.insert(
            0, f"`{command}` exits with {match.group(1)} in a copy of {folder}" + (f": {tail}" if tail else "")
        )
    if not lines:
        return None
    trace.note(
        session, "exectest", f"{command}: exit {match.group(1)}" + (f", rewrote {len(changed)}" if changed else "")
    )
    return "; ".join(lines)
