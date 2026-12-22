"""The issue desk: a candidate replaces the version at a graded path only if it ranks at least as high.

Ranking, in order: the file parses as its format; more hard checks pass; smaller total violation; a better
objective; a better reviewer grade. A criterion either side doesn't know is skipped, and a full tie goes to the
newer candidate. The version on disk is re-ranked when something other than the desk changed it. With a scorer,
a candidate offered without a score and the version on disk are scored together, by the records as they stand,
on what both of them report.

A refused candidate is kept as a draft: appends to its path build on it, so a file rewritten in parts is
offered whole. If the desk itself fails, the write goes through unchecked, as it would without the desk.
"""

import asyncio
import hashlib
import posixpath
import sys
import traceback
from collections import defaultdict
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

import taskbridge
from ple.container import Container, ContainerError, atomic_write, probe
from ple.manifest import Manifest
from ple.roundtrip import Parsed, check_issued, format_of, parse_in_worker


@dataclass(frozen=True)
class Score:
    hard_passed: int | None = None
    violation: float | None = None  # smaller is better
    objective: float | None = None  # higher is better; callers negate an objective they minimize
    grade: float | None = None  # higher is better


@dataclass(frozen=True)
class Issued:
    sha256: str
    size: int
    mtime: int
    parsed_ok: bool
    score: Score


@dataclass(frozen=True)
class Offer:
    issued: bool
    reason: str
    parsed: Parsed | None


GRADE_MARGIN = 2.0  # grades closer than this tie: a grader's own noise is about a point either way


def compare(new: tuple[bool, Score], old: tuple[bool, Score]) -> tuple[int, str]:
    """+1 if `new` ranks higher, -1 if lower, 0 on a tie; with the criterion that decided. Two grades closer
    than GRADE_MARGIN tie."""
    if new[0] != old[0]:
        return (1 if new[0] else -1), "parses"
    criteria = (
        ("hard_passed", new[1].hard_passed, old[1].hard_passed, 1),
        ("violation", new[1].violation, old[1].violation, -1),
        ("objective", new[1].objective, old[1].objective, 1),
        ("grade", new[1].grade, old[1].grade, 1),
    )
    for name, a, b, sign in criteria:
        if a is None or b is None or a == b or (name == "grade" and abs(a - b) < GRADE_MARGIN):
            continue
        return (sign if a > b else -sign), name
    return 0, "tie"


def _reason_issued(path: str, parsed: Parsed) -> str:
    if parsed.ok:
        line = f"issued {path}: {parsed.summary}"
    else:
        line = f"issued {path}; it does not parse: {parsed.summary}"
    if parsed.warnings:
        line += "; warnings: " + "; ".join(parsed.warnings)
    return line


class IssueDesk:
    def __init__(
        self,
        container: Container,
        manifest: Manifest,
        workers,
        on_kept: Callable[[str], None] | None = None,
        scorer: Callable[[str, bytes, Callable[[], Awaitable[bytes]]], Awaitable[tuple[Score, Score]]] | None = None,
    ):
        self.container = container
        self.scorer = scorer  # scores a new and an old version of a graded file together, by the records
        self.on_kept = on_kept  # told the path each time a better version on disk is kept
        self.manifest = manifest
        self.workers = workers
        self.issued: dict[str, Issued] = {}
        self.drafts: dict[str, bytes] = {}
        self.stubs: dict[str, tuple[int, int]] = {}  # placeholders the guard wrote at intake: (size, mtime)
        self._locks: dict[str, asyncio.Lock] = defaultdict(asyncio.Lock)

    def _norm(self, path: str) -> str:
        return posixpath.normpath(posixpath.join(self.manifest.workdir, path))

    def covers(self, path: str) -> bool:
        return self.manifest.covers(path)

    async def offer(self, path: str, data: bytes, score: Score = Score()) -> Offer:
        """Issues `data` at the graded `path` if it ranks at least as high as the version already there."""
        if not self.covers(path):
            raise ValueError(f"{path} is not a graded path")
        path = self._norm(path)
        async with self._locks[path]:
            try:
                return await self._offer(path, data, score)
            except Exception as exc:  # noqa: BLE001 - a desk failure must not cost the write
                return await self._unchecked(path, data, exc)

    async def append(self, path: str, data: bytes) -> Offer:
        """Appends `data` to the refused draft at the graded `path` if there is one, else to the file, and offers the whole."""
        if not self.covers(path):
            raise ValueError(f"{path} is not a graded path")
        path = self._norm(path)
        async with self._locks[path]:
            try:
                base = self.drafts.get(path)
                if base is None:
                    base = await self._current(path)
                return await self._offer(path, base + data, Score())
            except Exception as exc:  # noqa: BLE001 - a desk failure must not cost the write
                return await self._unchecked(path, data, exc, append=True)

    async def _current(self, path: str) -> bytes:
        info = await probe(self.container, path)
        return await self.container.read_file(path) if info.kind == "file" else b""

    async def _scores(self, path: str, data: bytes) -> tuple[Score, Score]:
        """The scorer's scores for `data` and the version on disk at `path`, judged together; empty scores
        without a scorer or when it fails."""
        if self.scorer is None:
            return Score(), Score()
        try:
            return await self.scorer(path, data, lambda: self._current(path))
        except taskbridge.Cancelled:
            raise
        except Exception as exc:  # noqa: BLE001 - the offer is ranked by parsing alone
            print(f"ple: scoring {path} skipped: {type(exc).__name__}: {exc}", file=sys.stderr, flush=True)
            return Score(), Score()

    async def _unchecked(self, path: str, data: bytes, exc: Exception, *, append: bool = False) -> Offer:
        # The plain write raises again if the trial was cancelled, so a cancel is never swallowed here.
        await self.container.write_file(path, data, append=append)
        print(f"ple: desk failed, wrote {path} unchecked:\n{traceback.format_exc()}", file=sys.stderr, flush=True)
        self.issued.pop(path, None)
        self.drafts.pop(path, None)
        return Offer(True, f"wrote {path} without the usual checks ({type(exc).__name__}: {exc})", None)

    async def _offer(self, path: str, data: bytes, score: Score) -> Offer:
        parsed = await parse_in_worker(self.workers, data, format_of(path))
        info = await probe(self.container, path)
        stub = self.stubs.get(path) == (info.size, info.mtime) and info.kind == "file"
        if info.kind not in ("missing", "dir") and not stub:
            record = self.issued.get(path)
            if record is None or (record.size, record.mtime) != (info.size, info.mtime) or info.kind != "file":
                on_disk = await check_issued(self.container, path, self.workers)
                old = (on_disk.ok, Score())
            else:
                old = (record.parsed_ok, record.score)
            new = (parsed.ok, score)
            if score == Score() and self.scorer is not None:  # both judged by the records as they stand now
                ours, theirs = await self._scores(path, data)
                new, old = (parsed.ok, ours), (old[0], theirs)
            verdict, criterion = compare(new, old)
            if verdict < 0:
                line = f"not issued: {path} already holds a version that ranks higher ({criterion}); the earlier version stays"
                if not parsed.ok:
                    line += f". The candidate does not parse: {parsed.summary}"
                print(f"ple: {line}", file=sys.stderr, flush=True)
                self.drafts[path] = data
                if self.on_kept is not None:
                    self.on_kept(path)
                line += ". Appends to this path build on the refused version until it is issued"
                return Offer(False, line, parsed)
        try:
            await atomic_write(self.container, path, data)
        except ContainerError as exc:
            return Offer(False, f"not issued: {exc}", parsed)
        after = await probe(self.container, path)
        self.issued[path] = Issued(hashlib.sha256(data).hexdigest(), after.size, after.mtime, parsed.ok, score)
        self.drafts.pop(path, None)
        return Offer(True, _reason_issued(path, parsed), parsed)
