"""Copies of the finished deliverables, taken before the independent check and put back where it leaves one worse.

The check corrects work that was complete when it began. When its budget ends or a call fails between an `rm` and
the rewrite, or after the first part of one, the trial would end with less than it had. So every deliverable is
copied first, outside the folders a grader reads, and compared with its copy when the check is over. A correction
stands; a file that is gone, empty or no longer opens does not.

One script in the container compares and restores, so a folder of any size costs one command. It says at its end
that it got there, and keeps a list of what it put back beside the copies: when its answer is lost, the next try
finds the rest to do and still tells the whole.
"""

import os
import posixpath
import secrets
import shlex
from collections.abc import AsyncIterator
from typing import NamedTuple

from ple import roundtrip
from ple.container import TEMP_MARK, Container
from ple.roundtrip import check_issued

# outside every graded folder, so a command that packages one never sees the copies
KEEP_DIR = os.environ.get("PLE_KEEP_DIR") or "/tmp/ple-keep"
COPY_SEC = 60
CLEAR_SEC = 30
MAX_KB = 200_000  # what the copies may take in the container; with more than that to copy there are none
MAX_COMPARED = 500  # files of one folder whose contents are compared; a missing or empty one is always seen
MAX_PARSED = 20  # changed files read back, the ones the task names first
MAX_NAMED = 40  # files of one folder that are named one by one

# A disk that keeps no owners or times still keeps the files, so each copy is tried without them too.
_COPY = r"""
copy_file() { cp -p "$1" "$2" || cp "$1" "$2"; }
copy_folder() { mkdir -p "$2" && { cp -Rp "$1/." "$2" || cp -R "$1/." "$2"; }; }
"""

_KEEP = r"""
copy() { if [ -d "$1" ]; then copy_folder "$1" "$2"; else copy_file "$1" "$2"; fi; }
keep() {  # number, path, its copy
  if [ -d "$2" ]; then kb=$(du -sk "$2/."); elif [ -f "$2" ]; then kb=$(du -skL "$2"); else return 0; fi 2>/dev/null
  kb=${kb%%[!0-9]*}
  if [ "${kb:-0}" -le "$left" ] && copy "$2" "$3" 2>/dev/null; then left=$((left - ${kb:-0})); echo "kept $1"
  else echo "left out $1"; fi
}
mkdir -p "$keep"
"""

# It prints a line for each file that is not as its copy: the number of the deliverable, what became of the file,
# and the file's name in the folder, empty for the deliverable itself. "failed" before what became of it is a copy
# that could not be put back. In an unfinished check a file left under half its size is taken for part of a rewrite,
# and so is one too large to read back that is any smaller.
_LOOK = r"""
back=0 lost=0 compared=0 changed=0
say() { printf '%s\t%s\t%s\n' "$1" "$2" "$3"; }
note() { say "$1" "$2" "$3" | tee -a "$keep/put-back" 2>/dev/null; }
aside() { away=$(mktemp -d "$keep/aside-XXXXXX") && [ -n "$away" ] && mv "$1" "$away/"; }
room() {  # makes sure that there is a folder here, and above it
  [ -d "$1" ] && return 0
  if [ -e "$1" ] || [ -h "$1" ]; then aside "$1" || return 1; fi
  room "$(dirname "$1")" && mkdir "$1"
}
clear_out() {  # moves away what a folder that holds no file still has: empty folders, links that lead nowhere
  [ -z "$(ls -A "$1")" ] && return 0
  away=$(mktemp -d "$keep/aside-XXXXXX") && [ -n "$away" ] &&
    find "$1/" -mindepth 1 -maxdepth 1 -exec mv {} "$away/" \;
}
restore() {  # number, why, the file, its copy, its name in the folder
  at=$(dirname "$3"); new="$at/.$(basename "$3")$mark"
  if { room "$at" && { [ ! -d "$3" ] || aside "$3"; } && copy_file "$4" "$new" && mv -f "$new" "$3"; } 2>/dev/null
  then back=$((back + 1)); [ "$back" -gt "$named" ] || note "$1" "$2" "$5"
  else rm -f "$new"; lost=$((lost + 1)); [ "$lost" -gt "$named" ] || say "$1" "failed $2" "$5"; fi
}
look() {  # number, the file, its copy, its name in the folder
  [ -f "$3" ] || return 0
  if [ ! -f "$2" ]; then
    if [ -n "$4" ] && [ "$finished" = 1 ]; then return 0; fi
    restore "$1" missing "$2" "$3" "$4"
  elif [ ! -s "$2" ]; then
    [ ! -s "$3" ] || restore "$1" empty "$2" "$3" "$4"
  else
    compared=$((compared + 1)); [ "$compared" -le "$most" ] || return 0
    now=$(($(wc -c < "$2"))); was=$(($(wc -c < "$3")))
    if [ "$finished" = 0 ] && [ "$now" -lt "$was" ] && { [ $((now * 2)) -lt "$was" ] || [ "$was" -gt "$reads" ]; }
    then restore "$1" "cut short" "$2" "$3" "$4"
    elif [ "$now" != "$was" ] || [ "$(cksum < "$2")" != "$(cksum < "$3")" ]; then
      changed=$((changed + 1)); [ "$changed" -gt "$named" ] || say "$1" changed "$4"
    fi
  fi
}
emptied() {  # whether the copy holds files and the folder none, now or before a try that got only part of it back
  [ -e "$keep/emptied-$1" ] && return 0
  [ -n "$(find "$3" -type f | head -n 1)" ] &&
    [ -z "$(find -L "$2/" -type f ! -name "*$temp*" 2>/dev/null | head -n 1)" ]
}
folder() {  # number, the folder, its copy
  if emptied "$@"; then
    touch "$keep/emptied-$1" 2>/dev/null
    if { room "$2" && clear_out "$2" && copy_folder "$3" "$2"; } 2>/dev/null
    then rm -f "$keep/emptied-$1"; note "$1" missing ""
    else say "$1" "failed missing" ""; fi
    return 0
  fi
  (cd "$3" && find . -type f ! -name "*$temp*") | {
    while IFS= read -r f; do look "$1" "$2/${f#./}" "$3/${f#./}" "${f#./}"; done
    [ "$back" -le "$named" ] || note "$1" more "$((back - named))"
  }
}
if [ -f "$keep/put-back" ]; then cat "$keep/put-back"; fi
"""


def _with(script: str, **settings: object) -> str:
    """The script with its settings as shell variables before it."""
    return " ".join(f"{name}={shlex.quote(str(value))}" for name, value in settings.items()) + _COPY + script


class Put(NamedTuple):
    path: str
    why: str  # what was wrong with it
    done: bool = True  # False when its copy could not be put back
    count: int = 1  # the files this stands for: more than one for the rest of a folder, when there are many


async def keep(c: Container, paths: list[str]) -> dict[str, str]:
    """Copies each of `paths` that exists, a file or a folder, into a folder of this call's own, and returns
    where: {path: copy}. Empty when one that exists could not be copied whole, because what has no copy would go
    unprotected."""
    folder, q = f"{KEEP_DIR}/{secrets.token_hex(4)}", shlex.quote
    copies = [f"{folder}/{n}-{posixpath.basename(p.rstrip('/'))}" for n, p in enumerate(paths)]
    script = _with(_KEEP, left=MAX_KB, keep=folder) + "\n".join(
        f"keep {n} {q(p.rstrip('/') or '/')} {q(copies[n])}" for n, p in enumerate(paths)
    )
    result = await c.exec(script + "\necho all", COPY_SEC)
    said = str(result.get("output") or "").split("\n")
    kept = {p: copies[n] for n, p in enumerate(paths) if f"kept {n}" in said}
    if not kept or "all" not in said or any(line.startswith("left out ") for line in said):
        await c.exec(f"rm -rf {q(folder)}", CLEAR_SEC)
        return {}
    return kept


def _folder(kept: dict[str, str]) -> str:
    return posixpath.dirname(next(iter(kept.values())))


async def drop(c: Container, kept: dict[str, str]) -> None:
    """Removes the folder `keep` made for its copies, with what `put_back` left beside them."""
    if kept:
        await c.exec(f"rm -rf {shlex.quote(_folder(kept))}", CLEAR_SEC)


async def _worse(c: Container, path: str, copy: str, workers, timeout_sec: float) -> bool:
    """Whether the file opened in the copy and no longer does, or a member of a package that did. A file that could
    not be fetched, or whose parser did not get through, is not judged."""
    now = await check_issued(c, path, workers, timeout_sec=timeout_sec)
    if now.ok or not now.judged:
        return False
    was = await check_issued(c, copy, workers, timeout_sec=timeout_sec)
    if now.broken:
        return bool((set(now.broken) & set(was.members)) - set(was.broken))
    return was.ok or bool(was.broken)


async def _run(c: Container, script: str, limit_sec: float) -> list[tuple[int, str, str]]:
    """The lines the script printed, as (number, what, name)."""
    result = await c.exec(f"{script}\nsay - end ''", max(1, int(limit_sec)))
    lines = [tuple(line.split("\t", 2)) for line in str(result.get("output") or "").split("\n")]
    if ("-", "end", "") not in lines:
        raise RuntimeError("the comparison with the copies did not get to its end")
    return [(int(line[0]), line[1], line[2]) for line in lines if len(line) == 3 and line[0].isdigit()]


async def put_back(
    c: Container, kept: dict[str, str], workers, *, finished: bool, limit_sec: float
) -> AsyncIterator[Put]:
    """Puts the copy back over each deliverable that is gone, empty or no longer opens, within about `limit_sec`,
    and yields each as it is told. `finished` is whether the check ended with an answer of its own. When it did, a
    file it removed from a folder stays out; when it did not, that file comes back, and so does one that was cut
    short. A call after one that failed goes on from there, and yields what that one put back too."""
    if not kept:
        return
    paths, q, told = list(kept), shlex.quote, set()
    head = _with(
        _LOOK,
        keep=_folder(kept),
        finished=int(finished),
        mark=TEMP_MARK + secrets.token_hex(4),
        temp=TEMP_MARK,
        named=MAX_NAMED,
        most=MAX_COMPARED,
        reads=roundtrip.MAX_READ_BYTES,
    )

    def at(n: int, name: str) -> tuple[str, str]:
        path, copy = paths[n], kept[paths[n]]
        return (f"{path.rstrip('/')}/{name}", f"{copy}/{name}") if name else (path, copy)

    def new(lines: list[tuple[int, str, str]]) -> list[Put]:
        """What the lines say was put back, or could not be, less what was yielded before."""
        found = []
        for n, what, name in lines:
            path = paths[n] if what == "more" else at(n, name)[0]
            if what == "changed" or path in told:
                continue
            told.add(path)
            if what == "more":
                found.append(Put(path, "missing", count=int(name)))
            else:
                found.append(Put(path, what.removeprefix("failed "), not what.startswith("failed ")))
        return found

    # the folders first and the outer ones before those inside them: with one that comes back whole, the
    # deliverables in it are there again
    ours = [f"{n} {q(path)} {q(copy)}" for n, (path, copy) in enumerate(kept.items())]
    outer = sorted(range(len(paths)), key=lambda n: len(paths[n].rstrip("/")))
    looks = [f"if [ -d {q(kept[paths[n]])} ]; then folder {ours[n]}; fi" for n in outer]
    looks += [f'if [ ! -d {q(kept[paths[n]])} ]; then look {ours[n]} ""; fi' for n in range(len(paths))]
    lines = await _run(c, head + "\n".join(looks), limit_sec / 2)
    for put in new(lines):
        yield put
    changed = {}
    for n, _, name in sorted((line for line in lines if line[1] == "changed"), key=lambda line: bool(line[2])):
        changed.setdefault(at(n, name)[0], (n, name))
    for path, (n, name) in list(changed.items())[:MAX_PARSED]:
        copy = at(n, name)[1]
        if path not in told and await _worse(c, path, copy, workers, limit_sec / 4):
            restore = f"restore {n} unreadable {q(path)} {q(copy)} {q(name)}"
            for put in new(await _run(c, head + restore, limit_sec / 4)):
                yield put
