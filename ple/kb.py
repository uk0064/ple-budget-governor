"""The project index: every project file digested once (in workers) and searchable by BM25.

Digests are JSON files under the serve container's `/tmp`; their parts go into an SQLite FTS5 table, whose
`bm25()` ranks search hits, and their tables into a plain table. The store keeps digests within one budget and
cached files (pulled PDFs, page images) within another, evicting the least recently used cached file first.
"""

import asyncio
import base64
import contextlib
import csv
import difflib
import hashlib
import io
import json
import os
import posixpath
import re
import shutil
import sqlite3
import tempfile
import threading
import time
import weakref
from collections import OrderedDict
from dataclasses import dataclass, field

import taskbridge
from ple import basis, docfacts, profiles, requirements, takeoff, trace
from ple.container import atomic_write, list_tree, pull
from ple.docfacts import Facts
from ple.documents import Register
from ple.manifest import Manifest
from ple.switches import enabled
from ple.workers import Workers

DIGEST_LIMIT = 400 << 20
CACHE_LIMIT = 300 << 20
MAX_QUERY_TOKENS = 32
SNIPPET_TOKENS = 12
_WORD = re.compile(r"\w+")


@dataclass(frozen=True)
class Hit:
    rel: str
    part: str
    title: str
    source: str
    score: float
    snippet: str


@dataclass(frozen=True)
class DocInfo:
    rel: str
    format: str
    parts: int
    tables: int
    scanned: int
    ocr: int
    error: str
    units: str | None = None
    notes: tuple[str, ...] = ()


class Store:
    """Folders for one trial's digests, index and cached files, each kept within its byte budget.

    The digest budget covers the digest files and the search index together; the cache budget covers pulled
    files, including one still being copied, and rendered pages.
    """

    def __init__(self, root: str, digest_limit: int = DIGEST_LIMIT, cache_limit: int = CACHE_LIMIT):
        self.root = root
        self.digest_limit, self.cache_limit = digest_limit, cache_limit
        self.index_path = os.path.join(root, "index.sqlite")
        self._digests: dict[str, int] = {}
        self._cached: OrderedDict[str, int] = OrderedDict()
        os.makedirs(os.path.join(root, "digests"), exist_ok=True)
        os.makedirs(os.path.join(root, "cache"), exist_ok=True)

    @property
    def digest_bytes(self) -> int:
        return sum(self._digests.values())

    def index_bytes(self) -> int:
        total = 0
        for suffix in ("", "-wal", "-journal", "-shm"):
            with contextlib.suppress(OSError):
                total += os.path.getsize(self.index_path + suffix)
        return total

    def digest_path(self, sha: str) -> str:
        return os.path.join(self.root, "digests", f"{sha}.json")

    def room_for_digest(self, size: int) -> bool:
        return self.digest_bytes + self.index_bytes() + size <= self.digest_limit

    def add_digest(self, sha: str, size: int) -> None:
        """Records the digest's size on disk; a later call for the same digest replaces the earlier size."""
        self._digests[sha] = size

    def cache_path(self, key: str, suffix: str) -> str:
        safe = re.sub(r"[^A-Za-z0-9_.-]", "_", key)[:120]
        return os.path.join(self.root, "cache", safe + suffix)

    def cached_bytes(self) -> int:
        return sum(self._cached.values())

    def _evict_oldest(self) -> None:
        old, _ = self._cached.popitem(last=False)
        with contextlib.suppress(OSError):
            os.unlink(old)

    def make_room(self, size: int) -> bool:
        """Evicts cached files until `size` more bytes fit; False when `size` alone is over the limit."""
        if size > self.cache_limit:
            return False
        while self._cached and self.cached_bytes() + size > self.cache_limit:
            self._evict_oldest()
        return True

    def keep(self, path: str) -> None:
        """Records a cached file, then removes the least recently used others until the cache fits its limit."""
        try:
            self._cached[path] = os.path.getsize(path)
        except OSError:
            return
        self._cached.move_to_end(path)
        while self.cached_bytes() > self.cache_limit and len(self._cached) > 1:
            self._evict_oldest()

    def touch(self, path: str) -> None:
        if path in self._cached:
            self._cached.move_to_end(path)

    def has(self, path: str) -> bool:
        return path in self._cached and os.path.exists(path)

    def close(self) -> None:
        shutil.rmtree(self.root, ignore_errors=True)


def fts_query(text: str) -> str:
    """A safe FTS5 query: the words of `text`, each quoted, joined with OR; empty when there are none."""
    words = _WORD.findall(text)[:MAX_QUERY_TOKENS]
    return " OR ".join(f'"{w}"' for w in words)


def _notes_of(digest: dict) -> list[str]:
    q = digest.get("quality") or {}
    scales = []
    for note in q.get("scale_notes", [])[:5]:
        ratio = docfacts.scale_ratio(note)
        scales.append(f"scale {note}" + (f" (1:{ratio:g})" if ratio else ""))
    return list(q.get("notes", [])) + scales


class Index:
    """The search index. Adding a file runs in a worker thread, so every method holds one lock."""

    def __init__(self, db_path: str):
        self.db = sqlite3.connect(db_path, check_same_thread=False)
        self._lock = threading.Lock()
        self.db.executescript(
            """
            CREATE VIRTUAL TABLE IF NOT EXISTS parts
                USING fts5(rel UNINDEXED, part UNINDEXED, title, source UNINDEXED, body,
                           tokenize='porter unicode61');
            CREATE TABLE IF NOT EXISTS tabs (rel TEXT, tid TEXT, rows TEXT, total INT, cut INT,
                                             PRIMARY KEY (rel, tid));
            CREATE TABLE IF NOT EXISTS docs (rel TEXT PRIMARY KEY, format TEXT, parts INT, tables INT,
                                             scanned INT, ocr INT, error TEXT, units TEXT, notes TEXT);
            CREATE TABLE IF NOT EXISTS refs (key TEXT, ident TEXT, rel TEXT, part TEXT, role TEXT, n INT,
                                             context TEXT);
            CREATE INDEX IF NOT EXISTS refs_key ON refs (key);
            """
        )

    def add(self, rel: str, digest: dict, refs: list[docfacts.Ref] | tuple = ()) -> None:
        """Indexes one file's digest and the identifiers it defines and mentions, replacing what the index held
        for `rel`."""
        q = digest.get("quality") or {}
        parts = [(rel, p["id"], p.get("title", ""), p.get("source", ""), p.get("text", "")) for p in digest["parts"]]
        tables = [
            (
                rel,
                t["id"],
                json.dumps(t["rows"], ensure_ascii=False),
                t.get("rows_total") or len(t["rows"]),
                bool(t.get("cut")),
            )
            for t in digest["tables"]
        ]
        doc = (
            rel,
            digest.get("format", ""),
            len(digest["parts"]),
            len(digest["tables"]),
            len(q.get("scanned", [])),
            len(q.get("ocr", [])),
            digest.get("error", ""),
            q.get("units"),
            json.dumps(_notes_of(digest), ensure_ascii=False),
        )
        ref_rows = [(docfacts.ref_key(r.ident), r.ident, rel, r.part, r.role, r.count, r.context) for r in refs]
        with self._lock, self.db:
            self.db.execute("DELETE FROM parts WHERE rel = ?", (rel,))
            self.db.execute("DELETE FROM tabs WHERE rel = ?", (rel,))
            self.db.execute("DELETE FROM docs WHERE rel = ?", (rel,))
            self.db.execute("DELETE FROM refs WHERE rel = ?", (rel,))
            self.db.executemany("INSERT INTO refs VALUES (?, ?, ?, ?, ?, ?, ?)", ref_rows)
            self.db.executemany("INSERT INTO parts (rel, part, title, source, body) VALUES (?, ?, ?, ?, ?)", parts)
            self.db.executemany(
                "INSERT OR REPLACE INTO tabs (rel, tid, rows, total, cut) VALUES (?, ?, ?, ?, ?)", tables
            )
            self.db.execute("INSERT INTO docs VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", doc)

    def _all(self, sql: str, args: tuple | list = ()) -> list:
        with self._lock:
            return self.db.execute(sql, args).fetchall()

    def refs(self, ident: str) -> list[tuple[str, str, str, str, int, str]]:
        """(ident, rel, part, role, count, context) for every place `ident` is defined, called out, listed or
        mentioned, matched without case, spaces, hyphens or dots."""
        return self._all(
            "SELECT ident, rel, part, role, n, context FROM refs WHERE key = ? ORDER BY rel, rowid",
            (docfacts.ref_key(ident),),
        )

    def ref_names(self, prefix: str = "", most: int = 5_000) -> list[str]:
        """Distinct identifiers whose matching form starts with that of `prefix`."""
        key = docfacts.ref_key(prefix)
        return [
            r[0]
            for r in self._all(
                "SELECT DISTINCT ident FROM refs WHERE substr(key, 1, ?) = ? LIMIT ?", (len(key), key, most)
            )
        ]

    def page_count(self, rel: str) -> int:
        """How many pages of `rel` the index holds (parts named p1, p2, ...)."""
        return sum(
            1 for (part,) in self._all("SELECT part FROM parts WHERE rel = ?", (rel,)) if re.fullmatch(r"p\d+", part)
        )

    def refs_by_role(self, role: str) -> list[tuple[str, str, str, str, int, str]]:
        """(key, ident, rel, part, count, context) of every row with `role`."""
        return self._all(
            "SELECT key, ident, rel, part, n, context FROM refs WHERE role = ? ORDER BY rel, rowid", (role,)
        )

    def search(self, query: str, k: int = 8, rel: str | None = None) -> list[Hit]:
        match = fts_query(query)
        if not match:
            return []
        sql = (
            "SELECT rel, part, title, source, bm25(parts, 0, 0, 2.0, 0, 1.0) AS rank, "
            f"snippet(parts, 4, '[', ']', '…', {SNIPPET_TOKENS}) FROM parts WHERE parts MATCH ?"
        )
        args: list = [match]
        if rel is not None:
            sql += " AND rel = ?"
            args.append(rel)
        sql += " ORDER BY rank LIMIT ?"
        args.append(max(1, k))
        try:
            rows = self._all(sql, args)
        except sqlite3.Error:
            return []
        return [Hit(r[0], r[1], r[2], r[3], round(-r[4], 3), " ".join(r[5].split())) for r in rows]

    def part(self, rel: str, part_id: str) -> dict | None:
        rows = self._all("SELECT part, title, body, source FROM parts WHERE rel = ? AND part = ?", (rel, part_id))
        return {"id": rows[0][0], "title": rows[0][1], "text": rows[0][2], "source": rows[0][3]} if rows else None

    def parts(self, rel: str) -> list[tuple[str, str, str]]:
        return self._all("SELECT part, title, source FROM parts WHERE rel = ? ORDER BY rowid", (rel,))

    def tables(self, rel: str) -> list[str]:
        return [r[0] for r in self._all("SELECT tid FROM tabs WHERE rel = ? ORDER BY rowid", (rel,))]

    def table(self, rel: str, table_id: str) -> list[list[str]] | None:
        info = self.table_info(rel, table_id)
        return info[0] if info else None

    def table_info(self, rel: str, table_id: str) -> tuple[list[list[str]], bool, int] | None:
        """A table's rows, whether the digest cut it, and how many rows the file has (when known)."""
        rows = self._all("SELECT rows, cut, total FROM tabs WHERE rel = ? AND tid = ?", (rel, table_id))
        return (json.loads(rows[0][0]), bool(rows[0][1]), rows[0][2]) if rows else None

    def docs(self) -> list[DocInfo]:
        rows = self._all("SELECT * FROM docs ORDER BY rowid")
        return [DocInfo(*r[:8], notes=tuple(json.loads(r[8] or "[]"))) for r in rows]

    def close(self) -> None:
        with self._lock:
            self.db.close()


# Intake: the project's files are listed, copied out of the task container one at a time, and digested in
# background worker calls while the trial goes on.
INTAKE_WAIT_SEC = 90
MAX_FILE_BYTES = 250_000_000
MAX_TEXT_CHARS = 10_000_000  # text read from one file; the rest is noted, not indexed
ZIP_MEMBER_BYTES = 100_000_000  # what a zip's members may unpack to, one at a time
FILE_TIMEOUT_SEC = 180
DIGEST_BUDGET_SEC = 1800
MIN_DIGEST_BYTES = 4096
BATCH_TIMEOUT_SEC = 60
TABLE_PAGES, TABLE_BATCH = 80, 10
OCR_PAGES, OCR_BATCH = 20, 5
DIGEST_TARGET = "workstation.digest:digest_file"
TABLES_TARGET = "workstation.digest:pdf_tables"
OCR_TARGET = "workstation.digest:ocr_pages"
DIGESTED = frozenset(
    [
        ".pdf",
        ".docx",
        ".docm",
        ".xlsx",
        ".xlsm",
        ".csv",
        ".tsv",
        ".txt",
        ".md",
        ".xml",
        ".json",
        ".log",
        ".yaml",
        ".yml",
        ".html",
        ".htm",
        ".dxf",
        ".ifc",
        ".png",
        ".jpg",
        ".jpeg",
        ".tif",
        ".tiff",
        ".zip",
    ]
)
KEPT = frozenset([".pdf", ".png", ".jpg", ".jpeg", ".tif", ".tiff"])  # kept in the cache so their pages can be shown
_PAGE_ID = re.compile(r"p(\d+)$")


@dataclass
class KbState:
    store: Store
    index: Index
    root: str
    files: list[tuple[str, int]] = field(default_factory=list)
    total: int = 0  # files in a format the digest reads
    others: int = 0  # files in other formats
    unlisted: int = 0  # files past the listing limit
    done: set[str] = field(default_factory=set)
    failed: dict[str, str] = field(default_factory=dict)
    skipped: dict[str, str] = field(default_factory=dict)
    duplicates: dict[str, str] = field(default_factory=dict)  # rel -> the rel it duplicates
    local: dict[str, str] = field(default_factory=dict)  # rel -> its copy in the cache
    sources: dict[str, tuple[str, int]] = field(default_factory=dict)  # rel -> container path and size
    digests: dict[str, str] = field(default_factory=dict)  # rel -> its digest file, once indexed
    queued: set[str] = field(default_factory=set)  # rels waiting to be digested
    ocr_pages: dict[str, int] = field(default_factory=dict)  # rel -> pages read by OCR
    ocr_parts: dict[str, frozenset[str]] = field(default_factory=dict)  # rel -> the part ids read by OCR (p3)
    ocr_failed: dict[tuple[str, int], str] = field(default_factory=dict)  # (rel, page) -> why OCR failed
    task: asyncio.Task | None = None
    finished: bool = False
    workers: Workers | None = None
    outputs: tuple[str, ...] = ()  # deliverable paths and folders
    images: list[tuple[str, int, str]] = field(default_factory=list)  # (rel, page, image) for the next turn
    images_used: int = 0
    viewed: set[tuple[str, int]] = field(default_factory=set)  # (rel, page) the model has seen as an image
    register: Register | None = None  # the trial's document register, told what each digest says
    facts: dict[str, Facts] = field(default_factory=dict)  # rel -> what its digest says about the document
    basis: tuple[int, list] | None = None  # (files indexed, requirement sentences) from the last look

    @property
    def ocr(self) -> int:
        return sum(self.ocr_pages.values())


_states: dict = {}


def _note_ocr(state: "KbState", rel: str, digest: dict) -> None:
    read = (digest.get("quality") or {}).get("ocr", [])
    state.ocr_pages[rel] = len(read)
    state.ocr_parts[rel] = frozenset(str(p) for p in read)


def read_by_ocr(session, rel: str, part: str | None) -> bool:
    """Whether the index read `part` of `rel` by OCR; with no part, whether every page it read was by OCR."""
    state = _states.get(session)
    if state is None or rel not in state.ocr_parts or not enabled("kb"):
        return False
    read = state.ocr_parts[rel]
    if part is not None:
        return part in read
    indexed = {row[0] for row in state.index.parts(rel)}
    return bool(read) and indexed <= read


def viewed(session, rel: str, part: str | None) -> bool:
    """Whether the model has seen the page `part` (p3) of `rel` as an image; with no part, any page of it."""
    state = _states.get(session)
    if state is None:
        return False
    pages = {f"p{page}" for r, page in state.viewed if r == rel}
    return bool(pages) if part is None else part in pages


def state_for(session) -> KbState | None:
    return _states.get(session)


def _outputs(manifest: Manifest) -> list[str]:
    root = posixpath.normpath(manifest.workdir)
    folders = [f for f in manifest.folders() if posixpath.normpath(f) != root]
    return [d.path for d in manifest.deliverables] + folders


def _order(files: list[tuple[str, int]], instruction: str, root: str) -> list[tuple[str, int]]:
    """Files the instruction names first, then smaller before larger, then shallower before deeper."""

    def key(item: tuple[str, int]):
        rel = posixpath.relpath(item[0], root)
        named = posixpath.basename(rel) in instruction or rel in instruction
        return (not named, item[1], rel.count("/"), rel)

    return sorted(files, key=key)


async def intake(session, manifest: Manifest, workers: Workers, register: Register | None = None) -> None:
    """Lists the project and starts digesting it in the background; waits up to INTAKE_WAIT_SEC for the digest.
    With `kb` off and `provenance` on, the index is built for the source check alone: no wait, no tools, no
    notes, and the document register is not told what the digests say.

    Never raises except when the trial is cancelled, and then it stops the digest and removes the store first.
    """
    if not (enabled("kb") or enabled("provenance")):
        return
    if not enabled("kb"):
        register = None
    try:
        root = posixpath.normpath(session.workdir)
        listed, found = await list_tree(session, root, _outputs(manifest))
        store = Store(tempfile.mkdtemp(prefix="ple-kb-"), digest_limit=DIGEST_LIMIT, cache_limit=CACHE_LIMIT)
        state = KbState(store, Index(store.index_path), root, files=listed, register=register)
        state.workers, state.outputs = workers, tuple(posixpath.normpath(o) for o in _outputs(manifest))
        state.unlisted = max(0, found - len(listed))
        _states[session] = state
        state.task = asyncio.create_task(_digest_all(session, state, workers))
        if enabled("kb"):
            await asyncio.wait({state.task}, timeout=INTAKE_WAIT_SEC)
    except (asyncio.CancelledError, taskbridge.Cancelled):
        await asyncio.shield(close(session))
        raise
    except Exception as exc:  # noqa: BLE001 - the trial goes on without the project index
        trace.note(session, "kb", f"intake failed: {type(exc).__name__}: {exc}"[:300])


async def _digest_all(session, state: KbState, workers: Workers) -> None:
    started = time.monotonic()
    queue = []
    for path, size in _order(state.files, getattr(session, "instruction", "") or "", state.root):
        if posixpath.splitext(path.lower())[1] in DIGESTED:
            queue.append((path, size))
        else:
            state.others += 1
    state.total = len(queue)
    for path, size in queue:
        rel = posixpath.relpath(path, state.root)
        state.sources[rel] = (path, size)
        state.queued.add(rel)
    seen: dict[str, str] = {}
    try:
        for n, (path, size) in enumerate(queue):
            rel = posixpath.relpath(path, state.root)
            if time.monotonic() - started > DIGEST_BUDGET_SEC:
                for later, _ in queue[n:]:
                    state.skipped[posixpath.relpath(later, state.root)] = "time budget"
                break
            try:
                outcome = await _digest_one(session, state, workers, n, rel, path, size, seen)
            except (asyncio.CancelledError, taskbridge.Cancelled):
                raise
            except Exception as exc:  # noqa: BLE001 - one file's failure does not stop the rest
                state.failed[rel] = f"{type(exc).__name__}: {exc}"[:200]
                outcome = f"failed: {state.failed[rel]}"
            finally:
                state.queued.discard(rel)
            trace.note(session, "kb", f"{rel}: {outcome}")
    finally:
        state.finished = True
        state.queued.clear()
        if state.total or state.others:
            trace.note(session, "kb", status_line(session))


def _skip(state: KbState, rel: str, why: str) -> str:
    state.skipped[rel] = why
    return f"skipped ({why})"


def _sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def _load(path: str) -> dict:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def _remove(*paths: str) -> None:
    for path in paths:
        with contextlib.suppress(OSError):
            os.unlink(path)


def _read_and_add(index: Index, rel: str, digest: dict) -> Facts | None:
    """What the digest says about its document, and the identifiers it holds, indexed with its parts. A failure to
    read them leaves the parts indexed without them."""
    try:
        found = docfacts.facts(rel, digest)
        ids = docfacts.refs(digest, number=found.number)
    except Exception:  # noqa: BLE001 - the parts are worth indexing without them
        found, ids = None, []
    index.add(rel, digest, ids)
    return found


async def _index_file(state: KbState, rel: str, digest: dict) -> None:
    found = await asyncio.to_thread(_read_and_add, state.index, rel, digest)
    if found is None:
        return
    state.facts[rel] = found
    if state.register is not None and enabled("docs"):
        try:
            state.register.add_facts(rel, found)
        except Exception as exc:  # noqa: BLE001 - the register keeps what the names say
            state.failed.setdefault(rel, f"document facts not recorded: {type(exc).__name__}: {exc}"[:200])


async def _index_digest(state: KbState, rel: str, out: str, sha: str) -> dict | str:
    """Loads the digest at `out` and indexes it for `rel`; the reason as text when it cannot be."""
    try:
        digest = await asyncio.to_thread(_load, out)
        written = os.path.getsize(out)
    except (OSError, ValueError) as exc:
        return f"digest unreadable: {type(exc).__name__}"
    if not state.store.room_for_digest(written - state.store._digests.get(sha, 0)):
        return "storage budget"
    state.store.add_digest(sha, written)
    await _index_file(state, rel, digest)
    state.digests[rel] = out
    _note_ocr(state, rel, digest)
    return digest


async def _digest_one(session, state: KbState, workers: Workers, n, rel, path, size, seen) -> str:
    store = state.store
    if size > MAX_FILE_BYTES:
        return _skip(state, rel, "too large")
    if not store.room_for_digest(MIN_DIGEST_BYTES):
        return _skip(state, rel, "storage budget")
    stem, ext = posixpath.splitext(posixpath.basename(rel))
    ext = ext.lower()
    if not store.make_room(size + (ZIP_MEMBER_BYTES if ext == ".zip" else 0)):
        return _skip(state, rel, "too large for the cache")
    local = store.cache_path(f"{n}-{stem}", ext)
    try:
        await pull(session, path, size, local)
    except (asyncio.CancelledError, taskbridge.Cancelled):
        _remove(local)
        raise
    except Exception as exc:  # noqa: BLE001 - one unreadable file does not stop the rest
        _remove(local)
        state.failed[rel] = f"copy failed: {type(exc).__name__}: {exc}"[:200]
        return state.failed[rel]
    sha = await asyncio.to_thread(_sha256, local)
    if sha in seen:
        _remove(local)
        state.duplicates[rel] = seen[sha]
        return f"same file as {seen[sha]}"
    seen[sha] = rel
    out = store.digest_path(sha)
    limits = {"max_text_chars": MAX_TEXT_CHARS, "zip_bytes": ZIP_MEMBER_BYTES, "pdf_lengths": enabled("pdflen")}
    args = {"path": local, "name": rel, "out": out, "limits": limits}
    result = await workers.call(DIGEST_TARGET, args, timeout_sec=FILE_TIMEOUT_SEC, background=True)
    if not result.ok:
        _remove(local, out, out + ".part")
        state.failed[rel] = result.error
        return f"failed: {result.error}"
    digest = await _index_digest(state, rel, out, sha)
    if isinstance(digest, str):
        _remove(local, out)
        if digest == "storage budget":
            return _skip(state, rel, digest)
        state.failed[rel] = digest
        return digest
    if ext in KEPT:
        store.keep(local)
        state.local[rel] = local
    else:
        _remove(local)
    if digest.get("error") and not digest["parts"]:
        state.failed[rel] = digest["error"]
        return f"failed: {digest['error']}"
    state.done.add(rel)
    outcome = f"{len(digest['parts'])} parts, {len(digest['tables'])} tables" + (
        f", error: {digest['error']}" if digest.get("error") else ""
    )
    if ext == ".pdf" and store.has(local):
        await _second_pass(state, workers, local, out, rel)
        again = await _index_digest(state, rel, out, sha)
        if isinstance(again, dict):
            outcome = f"{len(again['parts'])} parts, {len(again['tables'])} tables"
    return outcome


async def _second_pass(state: KbState, workers: Workers, local: str, out: str, rel: str) -> None:
    """Finds tables on a PDF's text pages and reads its scanned pages by OCR, in short background calls; the
    file is already searchable while this runs."""
    digest = await asyncio.to_thread(_load, out)
    scanned = set(digest["quality"].get("scanned", []))
    text_pages, scan_pages = [], []
    for part in digest["parts"]:
        m = _PAGE_ID.match(part["id"])
        if m:
            (scan_pages if part["id"] in scanned else text_pages).append(int(m.group(1)))
    text_pages = sorted(set(text_pages))[:TABLE_PAGES]
    scan_pages = sorted(set(scan_pages))[:OCR_PAGES]
    limits = {"table_seconds": BATCH_TIMEOUT_SEC - 10}
    for i in range(0, len(text_pages), TABLE_BATCH):
        args = {"path": local, "out": out, "pages": text_pages[i : i + TABLE_BATCH], "limits": limits}
        if not (await workers.call(TABLES_TARGET, args, timeout_sec=BATCH_TIMEOUT_SEC, background=True)).ok:
            break
    for i in range(0, len(scan_pages), OCR_BATCH):
        args = {"path": local, "pages": scan_pages[i : i + OCR_BATCH], "out": out}
        if not (await workers.call(OCR_TARGET, args, timeout_sec=BATCH_TIMEOUT_SEC, background=True)).ok:
            break


def status_line(session) -> str:
    """One line on how far the project index has got, for the model and the trial's log."""
    state = _states.get(session)
    if state is None:
        return ""
    notes = []
    if state.ocr:
        notes.append(f"{state.ocr} scanned pages read by OCR, inferred")
    if state.duplicates:
        notes.append(f"{len(state.duplicates)} duplicates")
    if state.failed:
        notes.append(f"{len(state.failed)} failed")
    if state.skipped:
        reasons = sorted(set(state.skipped.values()))
        notes.append(f"{len(state.skipped)} skipped: {', '.join(reasons)}")
    if state.others:
        notes.append(f"{state.others} other files not read")
    if state.unlisted:
        notes.append(f"{state.unlisted} files past the listing limit")
    if state.register is not None and enabled("docs") and (content := len(state.register.content_flagged())):
        notes.append(f"{content} not current by document content")
    line = f"Project index: {len(state.done)} of {state.total} files digested"
    if notes:
        line += f" ({'; '.join(notes)})"
    return line + (". Indexing continues." if not state.finished else ".")


async def close(session) -> None:
    """Stops the digest and removes the trial's store."""
    state = _states.pop(session, None)
    if state is None:
        return
    if state.task is not None and not state.task.done():
        state.task.cancel()
        with contextlib.suppress(BaseException):
            await asyncio.wait({state.task}, timeout=5)
    with contextlib.suppress(Exception):
        state.index.close()
    await asyncio.to_thread(state.store.close)


# The tools: what the model reads the project through.
MAX_READ_PARTS = 5
MAX_READ_CHARS = 20_000
MAX_TABLE_CHARS = 20_000
MAX_LIST_PARTS = 300
MAX_HITS = 20
MAX_IMAGES_PER_TURN = 2
MAX_IMAGES_PER_TRIAL = 24
IMAGE_PX = 1_600
IMAGE_TOKENS = 1_500  # what a page image costs the model, near enough, in place of its base64 length
MAX_RESIDENT_IMAGE_CHARS = 8_000_000  # base64 page images kept in the conversation; older ones become a note
IMAGE_STUB = "[an earlier page image, removed to keep the request small; ask for the page again if you need it]"
TOOL_TIMEOUT_SEC = 60
_RANGE = re.compile(r"p(\d+)\s*-\s*p?(\d+)$")
_TABLE_ID = re.compile(r"p(\d+)t\d+$")


def _tool(name: str, description: str, required: list[str], /, **properties: dict) -> dict:
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": description,
            "parameters": {"type": "object", "properties": properties, "required": required},
        },
    }


def _text(description: str) -> dict:
    return {"type": "string", "description": description}


_PATH = _text("The file's path, absolute or relative to the working directory.")
VIEW_DESCRIPTION = (
    "Look at a page of a PDF or an image file as a picture, which follows after the tool results. Use it to"
    " locate and interpret; take counts and dimensions from kb_read text, tables or CAD data, never from the"
    f" picture alone. At most {MAX_IMAGES_PER_TURN} per turn."
)
VIEW_DESCRIPTION_INFERRED = (
    "Look at a page of a PDF or an image file as a picture, which follows after the tool results. Take counts and"
    " dimensions from kb_read text, tables or CAD data where they hold them; a value that only the picture shows"
    " may be read from it, marked as inferred from the drawing. At most"
    f" {MAX_IMAGES_PER_TURN} per turn."
)

TOOLS = [
    _tool(
        "kb_search",
        "Search the project's documents by words. Every project file (PDF, Word, Excel, CSV, text, DXF, IFC, images)"
        " was digested at the start. Answers one line per hit: path, part, [source], score and a snippet.",
        ["query"],
        query=_text("Words to look for."),
        path=_text("Search only this file."),
        k={"type": "integer", "description": f"Hits to return, default 8, at most {MAX_HITS}."},
    ),
    _tool(
        "kb_read",
        "Read a project document from its digest. Without part: its parts (pages, sections, sheets) and tables."
        f" With part: their text; a part id such as `p3`, or a page range such as `p3-p5` (at most {MAX_READ_PARTS}"
        " parts).",
        ["path"],
        path=_PATH,
        part=_text("A part id or a page range."),
    ),
    _tool(
        "kb_table",
        "A table from a project document as CSV, by the id kb_read lists; a PDF table is `p<page>t<n>`, such as"
        " `p4t1`. With save_to, the whole table is also written to that path.",
        ["path", "table"],
        path=_PATH,
        table=_text("The table id."),
        save_to=_text("A path to write the whole table to as CSV."),
    ),
    _tool(
        "kb_refs",
        "Where a sheet, detail callout, equipment or device tag, grid line or spec section appears across the"
        " project: the file and page that define it (a title block), the callouts that point to it, drawing-index"
        " rows, and the pages that mention it with a count per page. Use it to trace references and to count tags"
        " from the vector text.",
        ["name"],
        name=_text("A sheet number, tag, grid line or spec section, such as S-501, AHU-1, grid C or 26 05 19."),
    ),
    _tool(
        "kb_view_page",
        VIEW_DESCRIPTION,
        ["path"],
        path=_PATH,
        page={"type": "integer", "description": "The page, from 1; default 1."},
    ),
    _tool(
        "kb_count",
        "Count across the project files (the current ones, where the document register tells them apart) from"
        " their CAD, model and drawing data: `block` inserts by block"
        " and layer (DXF), `element` model elements by type and storey (IFC), `tag` mentions of a tag per page,"
        " `length` drawn length by layer (DXF). Answers a CSV table with a total, the files counted and those left"
        " out as not current. With against, the counts are reconciled with a schedule column.",
        ["what"],
        what={"type": "string", "enum": list(takeoff.WHATS), "description": "What to count."},
        name=_text(
            "A block name, IFC type or tag; a trailing * matches by prefix, such as AHU-*. Needed for tag unless"
            " against names a schedule."
        ),
        layer=_text("A layer; a trailing * matches by prefix."),
        path=_text("Count only this file."),
        include_superseded={"type": "boolean", "description": "Also count files that are not current."},
        against=_text(
            "PATH:TABLE:COLUMN, or PATH:TABLE:COLUMN:QUANTITY_COLUMN: a schedule table (an id kb_read lists) whose"
            " column names the items, one per row or with their quantity."
        ),
    ),
]
TOOL_NAMES = frozenset(t["function"]["name"] for t in TOOLS)
_VIEW_AS_TEXT = (
    "Show the text of one page of a PDF or image file, with where it came from (vector text or OCR). Use kb_read"
    " for several pages."
)
SYSTEM_NOTE = (
    "\n\nProject index: every project file was digested at the start (text, tables, drawing and model data, scanned"
    " pages by OCR). Read project documents with kb_search and kb_read, and tables with kb_table, instead of"
    " parsing PDFs or spreadsheets with shell tools. kb_refs traces a sheet, tag, grid line or spec section across"
    " the project. Take counts and measurements from the vector text, tables and CAD data; a page image from"
    " kb_view_page is for locating and interpreting, never for a count on its own."
    " Text read by OCR is marked inferred: confirm it before you rely on it."
)
PICTURE_NOTE = (
    " Where no text, table or CAD data holds a value, read it from the page image and mark it as inferred from"
    " the drawing."
)
COUNT_NOTE = (
    " kb_count counts blocks, model elements, tags and drawn lengths across the {which} and reconciles them with a"
    " schedule: take quantities from it, not from reading or viewing pages."
)
_image_models: dict[str, bool] = {}


def images_allowed() -> bool:
    """Whether the model's measured profile says it takes image input."""
    model = os.environ.get("MODEL_NAME", "")
    if model not in _image_models:
        profile = profiles.load(model) if model else None
        _image_models[model] = bool(profile is not None and profile.image_input)
    return _image_models[model]


def view_description() -> str:
    """The page view's description: with `imagetext`, a picture may give a value no text holds, marked inferred."""
    return VIEW_DESCRIPTION_INFERRED if enabled("imagetext") else VIEW_DESCRIPTION


def tool_specs(session) -> list[dict]:
    try:
        if not enabled("kb") or session not in _states:
            return []
        offered = [t for t in TOOLS if t["function"]["name"] != "kb_count" or enabled("count")]
        if images_allowed():
            return [
                {**t, "function": {**t["function"], "description": view_description()}}
                if t["function"]["name"] == "kb_view_page"
                else t
                for t in offered
            ]
        return [
            {**t, "function": {**t["function"], "description": _VIEW_AS_TEXT}}
            if t["function"]["name"] == "kb_view_page"
            else t
            for t in offered
        ]
    except Exception:  # noqa: BLE001 - a broken profile file must not end the trial
        return list(TOOLS) if session in _states else []


def system_note(session) -> str:
    try:
        if not enabled("kb") or session not in _states:
            return ""
        which = "current files" if _states[session].register is not None and enabled("docs") else "project files"
        picture = PICTURE_NOTE if enabled("imagetext") and images_allowed() else ""
        return SYSTEM_NOTE + picture + (COUNT_NOTE.format(which=which) if enabled("count") else "")
    except Exception:  # noqa: BLE001 - the note is optional
        return ""


def intake_note(session) -> str:
    """The index's status after the instruction, with the scanned, failed and partly read files and the drawing
    units; empty when the index cannot say."""
    try:
        return _intake_note(session)
    except Exception:  # noqa: BLE001 - the note is optional
        return ""


def _intake_note(session) -> str:
    state = _states.get(session)
    if state is None or not enabled("kb"):
        return ""
    lines = [status_line(session)]
    docs = state.index.docs()
    scanned = [d.rel for d in docs if d.scanned]
    if scanned:
        lines.append("Scanned files (their text is read by OCR and inferred): " + _names(scanned))
    if state.failed:
        lines.append("Not read: " + _names([f"{rel} ({why[:80]})" for rel, why in state.failed.items()]))
    partly = [f"{d.rel} ({d.notes[0][:80]})" for d in docs if d.notes]
    if partly:
        lines.append("Read in part (kb_read on the file lists the notes): " + _names(partly, 8))
    units = [f"{d.rel} {d.units}" for d in docs if d.units]
    if units:
        lines.append("Drawing and model units: " + _names(units))
    if state.register is not None and enabled("docs"):
        if content := state.register.content_note():
            lines.append(content)
        if loose := reconcile(session):
            lines.append("Drawing references that do not close:\n" + "\n".join(f"- {line}" for line in loose))
    return "\n\n" + "\n".join(lines)


def _names(items: list[str], most: int = 12) -> str:
    shown = ", ".join(items[:most])
    return shown + (f" and {len(items) - most} more" if len(items) > most else "")


async def call(session, name: str, args: dict) -> str | None:
    """Runs a kb tool and returns its answer, or None when `name` is not one; errors come back as text."""
    state = _states.get(session)
    if state is None or name not in TOOL_NAMES or not enabled("kb"):
        return None
    if name == "kb_count" and not enabled("count"):
        return None
    if not isinstance(args, dict):
        return "error: arguments must be an object"
    try:
        if name == "kb_search":
            return await _search(session, state, args)
        if name == "kb_read":
            return await _read(session, state, args)
        if name == "kb_table":
            return await _table(session, state, args)
        if name == "kb_refs":
            return _refs(session, state, args)
        if name == "kb_count":
            return _count(session, state, args)
        return await _view(session, state, args)
    except taskbridge.Cancelled:
        raise
    except _Refusal as exc:
        return f"error: {exc}"
    except Exception as exc:  # noqa: BLE001 - a kb tool must never end the trial
        return f"error: {name} could not run: {type(exc).__name__}: {exc}"[:500]


class _Refusal(Exception):
    """A request the tool answers with an error line."""


def _string(args: dict, key: str, required: bool = True) -> str | None:
    value = args.get(key)
    if value is None and not required:
        return None
    if not isinstance(value, str) or not value.strip():
        raise _Refusal(f"{key} must be a non-empty string")
    return value.strip()


def _int(args: dict, key: str, default: int) -> int:
    value = args.get(key, default)
    if isinstance(value, str) and value.strip().isdigit():
        value = int(value)
    if isinstance(value, bool) or not isinstance(value, int):
        raise _Refusal(f"{key} must be a whole number")
    return value


def _rel_of(state: KbState, path: str) -> str:
    path = path.strip()
    if posixpath.isabs(path):
        rel = posixpath.relpath(posixpath.normpath(path), state.root)
        if rel.startswith(".."):
            raise _Refusal(f"{path} is outside the working directory {state.root}")
        return rel
    return posixpath.normpath(path)


def _resolve(session, state: KbState, path: str) -> str:
    """The indexed rel for `path`; a duplicate gives the file it duplicates."""
    rel = _rel_of(state, path)
    rel = state.duplicates.get(rel, rel)
    if rel in state.digests:
        return rel
    if rel in state.queued:
        raise _Refusal(f"{rel} is not digested yet. {status_line(session)} Use read_file or bash meanwhile.")
    if rel in state.skipped:
        raise _Refusal(f"{rel} was not digested ({state.skipped[rel]}); use read_file or bash")
    if rel in state.failed:
        raise _Refusal(f"{rel} could not be read ({state.failed[rel][:200]}); use read_file or bash")
    listed = {posixpath.relpath(p, state.root) for p, _ in state.files}
    if rel in listed:
        raise _Refusal(f"{rel} is in a format the index does not read; use read_file or bash")
    close = difflib.get_close_matches(rel, list(state.digests), n=3)
    raise _Refusal(f"no project file {rel}" + (f"; did you mean {', '.join(close)}?" if close else ""))


async def _search(session, state: KbState, args: dict) -> str:
    query = _string(args, "query")
    path = _string(args, "path", required=False)
    k = min(max(_int(args, "k", 8), 1), MAX_HITS)
    rel = _resolve(session, state, path) if path else None
    hits = state.index.search(query, k=k, rel=rel)
    marks = {h.rel: _mark(state, h.rel) for h in hits}
    hits = sorted(hits, key=lambda h: bool(marks[h.rel]))  # stable: current files first, each group by score
    lines = [f"{h.rel}{marks[h.rel]} {h.part} [{h.source}] {h.score:g}: {h.snippet}" for h in hits]
    if not lines:
        lines = [f"no matches for {query!r}" + (f" in {rel}" if rel else "")]
    if not state.finished:
        lines.append(status_line(session))
    return "\n".join(lines)


def _pages_of(ids: list[str], spec: str) -> list[str]:
    wanted: list[str] = []
    for item in (x.strip() for x in spec.split(",")):
        if not item:
            continue
        m = _RANGE.match(item)
        if m:
            first, last = int(m.group(1)), int(m.group(2))
            if last < first or last - first > 1000:
                raise _Refusal(f"bad page range {item}")
            span = [f"p{n}" for n in range(first, last + 1) if f"p{n}" in ids]
            if not span:
                raise _Refusal(f"no parts in {item}; the parts run {ids[0]} to {ids[-1]}")
            wanted += span
        elif item in ids:
            wanted.append(item)
        else:
            sample = ", ".join(ids[:8]) + (" ..." if len(ids) > 8 else "")
            raise _Refusal(f"no part {item}; parts are {sample}")
    return list(dict.fromkeys(wanted))


async def _read(session, state: KbState, args: dict) -> str:
    rel = _resolve(session, state, _string(args, "path"))
    spec = _string(args, "part", required=False)
    listing = state.index.parts(rel)
    if spec is None:
        info = next((d for d in state.index.docs() if d.rel == rel), None)
        head = f"{rel}: {info.format}, {info.parts} parts, {info.tables} tables" if info else rel
        if info and info.units:
            head += f", units {info.units}"
        if info and info.error:
            head += f", error: {info.error}"
        lines = [head]
        if (about := _document_line(state, rel)) is not None:
            lines.append(about)
        lines += [
            f"drawing graph: {context}"
            for _, _, cut_rel, _, _, context in state.index.refs_by_role("cut")
            if cut_rel == rel
        ]
        if info and info.notes:
            lines.append("notes: " + "; ".join(info.notes[:10]))
        lines += [f"{pid} | {title} | {source}" for pid, title, source in listing[:MAX_LIST_PARTS]]
        if len(listing) > MAX_LIST_PARTS:
            lines.append(f"... {len(listing) - MAX_LIST_PARTS} more parts; search with kb_search path={rel}")
        tables = state.index.tables(rel)
        lines.append("tables: " + (_names(tables, 60) if tables else "none"))
        return "\n".join(lines)
    ids = [pid for pid, _, _ in listing]
    if not ids:
        raise _Refusal(f"{rel} has no parts")
    wanted = _pages_of(ids, spec)
    shown, rest = wanted[:MAX_READ_PARTS], wanted[MAX_READ_PARTS:]
    scanned = [pid for pid, _, source in listing if source == "none" and pid in shown]
    out, used = [], 0
    if scanned and rel.lower().endswith(".pdf"):
        pages = [int(pid[1:]) for pid in scanned if _PAGE_ID.match(pid)]
        earlier = [p for p in pages if (rel, p) in state.ocr_failed]
        if earlier:
            out.append(
                f"[OCR failed earlier on page {', '.join(map(str, earlier))}: {state.ocr_failed[rel, earlier[0]]}]"
            )
        todo = [p for p in pages if (rel, p) not in state.ocr_failed]
        if todo and (failure := await _ocr_now(session, state, rel, todo)):
            out.append(f"[OCR failed on page {', '.join(map(str, todo))}: {failure}; try kb_view_page]")
    for pid in shown:
        part = state.index.part(rel, pid) or {"text": "", "source": "?"}
        text = part["text"] or "(no text on this part)"
        if used + len(text) > MAX_READ_CHARS:
            out.append(f"== {rel} {pid} ({part['source']}) ==\n{text[: max(0, MAX_READ_CHARS - used)]}")
            out.append(f"[cut at {MAX_READ_CHARS} characters; read fewer parts]")
            rest = []
            break
        out.append(f"== {rel} {pid} ({part['source']}) ==\n{text}")
        used += len(text)
    if rest:
        out.append(f"[parts {rest[0]}-{rest[-1]} not shown: at most {MAX_READ_PARTS} parts per call]")
    return "\n".join(out)


async def _local(session, state: KbState, rel: str) -> str:
    """The cached copy of `rel`, pulled again when the cache dropped it."""
    path = state.local.get(rel)
    if path and state.store.has(path):
        state.store.touch(path)
        return path
    source, size = state.sources[rel]
    if not state.store.make_room(size):
        raise _Refusal(f"{rel} is too large to copy for this ({size} bytes)")
    key = hashlib.sha256(rel.encode()).hexdigest()[:16]
    path = state.store.cache_path(f"r-{key}", posixpath.splitext(rel)[1].lower())
    try:
        await pull(session, source, size, path)
    except BaseException:
        _remove(path)
        raise
    state.store.keep(path)
    state.local[rel] = path
    return path


async def _redo(state: KbState, rel: str) -> None:
    digest = await asyncio.to_thread(_load, state.digests[rel])
    await _index_file(state, rel, digest)
    _note_ocr(state, rel, digest)


async def _ocr_now(session, state: KbState, rel: str, pages: list[int]) -> str:
    """Reads `pages` by OCR now; the reason when some could not be read, which is kept so no page is tried twice."""
    local = await _local(session, state, rel)
    args = {"path": local, "pages": pages, "out": state.digests[rel]}
    result = await state.workers.call(OCR_TARGET, args, timeout_sec=TOOL_TIMEOUT_SEC)
    done = set(result.value.get("ocr", [])) if result.ok and isinstance(result.value, dict) else set()
    why = result.error if not result.ok else (result.value or {}).get("error", "")
    await _redo(state, rel)  # pages read before a failure were saved
    missed = [p for p in pages if f"p{p}" not in done]
    for page in missed:
        state.ocr_failed[rel, page] = (why or "no text found")[:200]
    return (why or "no text found")[:200] if missed else ""


def _csv(rows: list[list]) -> str:
    out = io.StringIO()
    csv.writer(out, lineterminator="\n").writerows(rows)
    return out.getvalue()


async def _table(session, state: KbState, args: dict) -> str:
    rel = _resolve(session, state, _string(args, "path"))
    tid = _string(args, "table")
    save_to = _string(args, "save_to", required=False)
    info = state.index.table_info(rel, tid)
    rows = info[0] if info else None
    m = _TABLE_ID.match(tid)
    if rows is None and m and rel.lower().endswith(".pdf"):
        digest = await asyncio.to_thread(_load, state.digests[rel])
        page = int(m.group(1))
        if page not in digest["quality"].get("table_pages_done", []):
            local = await _local(session, state, rel)
            args = {"path": local, "out": state.digests[rel], "pages": [page]}
            result = await state.workers.call(TABLES_TARGET, args, timeout_sec=TOOL_TIMEOUT_SEC)
            if result.ok:
                await _redo(state, rel)
                info = state.index.table_info(rel, tid)
                rows = info[0] if info else None
    if rows is None or info is None:
        tables = state.index.tables(rel)
        raise _Refusal(f"no table {tid} in {rel}; tables are " + (_names(tables, 30) if tables else "none"))
    _, cut, total = info
    text, shown = "", 0
    if cut:
        text = (
            f"[the file has {total} rows; the digest kept the first {len(rows)}: read the rest with bash]\n"
            if total and total > len(rows)
            else f"[the digest kept the first {len(rows)} rows; the file has more: read the rest with bash]\n"
        )
    for n in range(len(rows)):
        line = _csv([rows[n]])
        if len(text) + len(line) > MAX_TABLE_CHARS:
            break
        text, shown = text + line, n + 1
    if shown < len(rows):
        text += f"[first {shown} of {len(rows)} rows; use save_to to write the whole table]\n"
    if cut and save_to:
        text += "[save_to writes the rows the digest kept, not the whole file]\n"
    if save_to:
        target = save_to if posixpath.isabs(save_to) else posixpath.join(state.root, save_to)
        target = posixpath.normpath(target)
        if any(target == o or target.startswith(o + "/") for o in state.outputs):
            raise _Refusal(
                f"{target} is a deliverable path; save the table elsewhere and build the deliverable from it"
            )
        await atomic_write(session, target, _csv(rows).encode())
        text += f"[the whole table, {len(rows)} rows, is saved to {target}]\n"
    return text.rstrip("\n")


async def _view(session, state: KbState, args: dict) -> str:
    rel = _resolve(session, state, _string(args, "path"))
    page = _int(args, "page", 1)
    if posixpath.splitext(rel.lower())[1] not in KEPT:
        raise _Refusal("kb_view_page shows PDF pages and image files; read other files with kb_read")
    if page < 1:
        raise _Refusal("page counts from 1")
    if not images_allowed():
        part = state.index.part(rel, f"p{page}")
        if part is None:
            raise _Refusal(f"{rel} has no page {page}")
        return f"This model takes no images, so here is the text of {rel} page {page} ({part['source']}):\n" + (
            part["text"][:MAX_READ_CHARS] or "(no text on this page)"
        )
    if state.images_used >= MAX_IMAGES_PER_TRIAL:
        raise _Refusal(
            f"the limit of {MAX_IMAGES_PER_TRIAL} page images per trial is reached; read the page with kb_read"
        )
    if len(state.images) >= MAX_IMAGES_PER_TURN:
        raise _Refusal(f"at most {MAX_IMAGES_PER_TURN} page images per turn; ask for this page again next turn")
    key = hashlib.sha256(f"{rel}#{page}".encode()).hexdigest()[:16]
    image = state.store.cache_path(f"view-{key}", ".jpg")
    local = await _local(session, state, rel)
    args = {"path": local, "page": page, "out": image, "max_px": IMAGE_PX}
    result = await state.workers.call("workstation.render:render_page", args, timeout_sec=TOOL_TIMEOUT_SEC)
    if not result.ok:
        raise _Refusal(f"{rel} page {page} could not be drawn: {result.error}")
    info = result.value
    if info.get("error"):
        raise _Refusal(f"{rel}: {info['error']}")
    state.store.keep(image)
    state.images.append((rel, page, image))
    state.images_used += 1
    state.viewed.add((rel, page))
    return (
        f"{rel} page {page} of {info['pages']} ({info['width']}x{info['height']} px) follows as an image after the"
        " tool results. Use it to locate and interpret; take counts and dimensions from kb_read text, tables or CAD"
        + (
            " data where they hold them; a value only the picture shows may be read from it, marked as inferred."
            if enabled("imagetext")
            else " data, not from the picture alone."
        )
    )


MAX_REF_FILES = 40
MAX_REF_PAGES = 30
MAX_RECONCILE_LINES = 15
_ROLE_ORDER = {"defines": 0, "callout": 1, "listed": 2, "row": 3, "mentions": 4}


def _document_line(state: KbState, rel: str) -> str | None:
    """What the document says about itself and whether it is current, for kb_read's listing."""
    f = state.facts.get(rel)
    if f is None or state.register is None or not enabled("docs"):
        return None
    said = " ".join(x for x in (f.kind, f.number, f"rev {f.revision}" if f.revision else None) if x)
    said = ", ".join(x for x in (said, f.date, f.status) if x)
    ok, why = state.register.current(rel)
    return f"document: {said}; " + (f"current ({why})" if ok and why else "current" if ok else f"not current ({why})")


def _mark(state: KbState, rel: str) -> str:
    """ " [not current: why]" for a file the register flags; empty otherwise."""
    if state.register is None or not enabled("docs"):
        return ""
    reasons = state.register.flag_reasons().get(rel)
    return f" [not current: {reasons[0][:160]}]" if reasons else ""


MAX_SOURCE_CHARS = 200_000


def stamp(session) -> tuple[int, int]:
    """A mark that changes whenever a file joins the index or OCR reads more of a file's scanned pages, so an
    answer read from the index can be kept until then."""
    state = _states.get(session)
    return (len(state.digests), sum(state.ocr_pages.values())) if state is not None else (0, 0)


def _cited_rel(state: KbState, ref: str) -> str | None:
    """The indexed file a cited name means: the same path, a path ending in it, or the one file of that name."""
    ref = posixpath.normpath(ref.strip().lstrip("/"))
    ref = state.duplicates.get(ref, ref)
    if ref in state.digests:
        return ref
    ending = [rel for rel in state.digests if rel.endswith("/" + ref)]
    if ending:
        return ending[0] if len(ending) == 1 else None  # two folders hold a file of that name: not guessed
    base = posixpath.basename(ref).lower()
    named = [rel for rel in state.digests if posixpath.basename(rel).lower() == base]
    return named[0] if len(named) == 1 else None


def _unread(state: KbState, rel: str) -> bool:
    """Whether some of the file's text is not in the index: scanned pages OCR has not read, or text the digest
    did not read."""
    doc = next((d for d in state.index.docs() if d.rel == rel), None)
    if doc is None:
        return False
    if doc.scanned > max(doc.ocr, state.ocr_pages.get(rel, 0)):
        return True
    return any("not read" in note for note in doc.notes)


def _whole(state: KbState, rel: str, ids: list[str]) -> str | None:
    """The file's text, part after part; None when it is longer than MAX_SOURCE_CHARS."""
    chunks, used = [], 0
    for part_id in ids:
        body = (state.index.part(rel, part_id) or {}).get("text") or ""
        used += len(body)
        if used > MAX_SOURCE_CHARS:
            return None
        chunks.append(body)
    return "\n".join(chunks)


CORPUS_CHARS = 2_000_000  # text kept per file for the source check
CORPUS_TOTAL_CHARS = 12_000_000  # text kept in all; the files past it count as unread
CORPUS_WAIT_SEC = 30  # how long the source check waits for a digest still running
_corpus_kept: "weakref.WeakKeyDictionary" = weakref.WeakKeyDictionary()  # the index's state and its texts


async def corpus(session, wait_sec: float = CORPUS_WAIT_SEC) -> tuple[dict[str, str], int] | None:
    """The text of every indexed project file (rel to text, at most CORPUS_CHARS each) and how many files the
    index could not read, or has not read yet, in whole or in part; None without an index. Waits up to
    `wait_sec` for a digest still running."""
    state = _states.get(session)
    if state is None:
        return None
    if state.task is not None and not state.task.done() and wait_sec > 0:
        await asyncio.wait({state.task}, timeout=wait_sec)
    key = (stamp(session), len(state.done), len(state.failed), state.total)
    kept = _corpus_kept.get(session)
    if kept is not None and kept[0] == key:
        return kept[1]
    found = await asyncio.to_thread(_corpus_texts, state)
    _corpus_kept[session] = (key, found)
    return found


def _corpus_texts(state: KbState) -> tuple[dict[str, str], int]:
    texts, total, over = {}, 0, 0
    for doc in state.index.docs():
        if total >= CORPUS_TOTAL_CHARS:
            over += 1
            continue
        chunks, used = [], 0
        cap = min(CORPUS_CHARS, CORPUS_TOTAL_CHARS - total)
        for part_id, _, _ in state.index.parts(doc.rel):
            body = (state.index.part(doc.rel, part_id) or {}).get("text") or ""
            chunks.append(body[: max(0, cap - used)])
            used += len(body)
            if used >= cap:
                break
        for table_id in state.index.tables(doc.rel) if used < cap else []:
            for row in state.index.table(doc.rel, table_id) or []:
                line = " ".join(str(cell) for cell in row)
                if used + len(line) > cap:
                    break
                chunks.append(line)
                used += len(line)
        texts[doc.rel] = "\n".join(chunks)
        total += min(used, cap)
    pending = max(0, state.total - len(state.done) - len(state.failed))
    unread = len(state.failed) + pending + over + sum(1 for rel in texts if _unread(state, rel))
    return texts, unread


def source_texts(session, source: str) -> list[tuple[str, str]] | None:
    """Where a requirement's source points and the text there, for each project file it cites: the cited page
    when the file has a page of that number, then the whole file (a printed page number need not be the file's
    page). None when the source names no indexed project file, only published standards, or a file that cannot
    be read whole (longer than MAX_SOURCE_CHARS, scanned pages OCR has not read, or text the digest did not
    read): there a missing limit cannot be told from an unread one."""
    state = _states.get(session)
    if state is None or not enabled("kb"):
        return None
    readings = []
    for ref in requirements.source_files(source):
        rel = _cited_rel(state, ref)
        if rel is None or getattr(state.facts.get(rel), "kind", "") == "standard":
            continue
        ids = [pid for pid, _, _ in state.index.parts(rel)]
        whole = None if _unread(state, rel) else _whole(state, rel, ids)
        if whole is None:
            return None
        pid = requirements.cited_part(source)
        if pid in ids:
            readings.append((f"{rel} {pid}", (state.index.part(rel, pid) or {}).get("text") or ""))
        readings.append((rel, whole))
    return readings if any(text.strip() for _, text in readings) else None


def requirement_sentences(session) -> list[basis.Sentence]:
    """Sentences that state a requirement with an amount, in the current criteria and specifications, at most
    basis.MAX_SENTENCES; each names its file and part. Empty without the document register, which alone tells
    a current document from one it replaced."""
    state = _states.get(session)
    if state is None or not enabled("kb") or state.register is None or not enabled("docs"):
        return []
    if state.basis is not None and state.basis[0] == len(state.digests):
        return state.basis[1]
    found: list[basis.Sentence] = []
    for rel, f in sorted(state.facts.items()):
        if f.kind not in ("criteria", "specification") or rel in state.duplicates or _mark(state, rel):
            continue
        for pid, _, _ in state.index.parts(rel):
            part = state.index.part(rel, pid)
            found += basis.requirement_sentences(part["text"] if part else "", f"{rel} {pid}")
            if len(found) >= basis.MAX_SENTENCES:
                break
        if len(found) >= basis.MAX_SENTENCES:
            break
    found = found[: basis.MAX_SENTENCES]
    state.basis = (len(state.digests), found)
    return found


def _refs(session, state: KbState, args: dict) -> str:
    name = _string(args, "name")
    rows = state.index.refs(name)
    if not rows:
        names = state.index.ref_names(docfacts.ref_key(name)[:1])
        close = difflib.get_close_matches(name, names, n=5, cutoff=0.6)
        line = f"no project file mentions {name}" + (f"; close: {', '.join(close)}" if close else "")
        return line + (f"\n{status_line(session)}" if not state.finished else "")
    shown = max((r[0] for r in rows), key=[r[0] for r in rows].count)
    defined = [f"{rel} {part}{_mark(state, rel)}" for _, rel, part, role, _, _ in rows if role == "defines"]
    lines = [
        f"{shown} is defined in " + (", ".join(defined) if defined else "no project file (no title block names it)")
    ]
    by_file: dict[str, dict[str, list[str]]] = {}
    for _, rel, part, role, n, context in rows:
        if role == "defines":
            continue
        if role == "row":
            item = f"{part} ({context})"
        elif role == "callout":
            item = f"{part} ({context})" + (f" and {n - 1} more" if n > 1 else "")
        else:
            item = f"{part} ({n})"
        by_file.setdefault(rel, {}).setdefault(role, []).append(item)
    ordered = sorted(by_file, key=lambda rel: (bool(_mark(state, rel)), rel))
    for rel in ordered[:MAX_REF_FILES]:
        tables = {item.split(" row ", 1)[0] for item in by_file[rel].get("row", [])}
        if tables and "mentions" in by_file[rel]:  # a spreadsheet's sheet text repeats its table
            by_file[rel]["mentions"] = [i for i in by_file[rel]["mentions"] if i.split(" (", 1)[0] not in tables]
        for role in sorted(by_file[rel], key=_ROLE_ORDER.get):
            items = by_file[rel][role]
            if not items:
                continue
            more = f" and {len(items) - MAX_REF_PAGES} more" if len(items) > MAX_REF_PAGES else ""
            label = "table" if role == "row" else role
            lines.append(f"{rel}{_mark(state, rel)}: {label} {', '.join(items[:MAX_REF_PAGES])}{more}")
    if len(ordered) > MAX_REF_FILES:
        lines.append(f"... and {len(ordered) - MAX_REF_FILES} more files")
    lines += _cut_notes(state)
    if not state.finished:
        lines.append(status_line(session))
    return "\n".join(lines)


MAX_TAG_NAMES = 500  # tags a trailing * may match in one count


def _count(session, state: KbState, args: dict) -> str:
    what = _string(args, "what")
    if what not in takeoff.WHATS:
        raise _Refusal(f"what must be one of {', '.join(takeoff.WHATS)}")
    name = _string(args, "name", required=False)
    layer = _string(args, "layer", required=False)
    path = _string(args, "path", required=False)
    against = _string(args, "against", required=False)
    include = args.get("include_superseded") in (True, "true", "True")
    if what == "tag" and not name and not against:
        raise _Refusal("name is needed to count tags (a trailing * matches by prefix), unless against names a schedule")
    schedule = _schedule(session, state, against) if against else None
    docs = {d.rel: d for d in state.index.docs()}
    rels = [_resolve(session, state, path)] if path else [rel for rel in docs if rel not in state.duplicates]
    if schedule is not None:  # the schedule is what the count is compared with, not part of it
        rels = [rel for rel in rels if rel != schedule[4]]
    allowed = [rel for rel in rels if path or include or not _mark(state, rel)]
    stale = [rel for rel in rels if rel not in allowed]
    t = takeoff.new(what)
    paper = 0
    if what == "tag":
        idents = _tag_idents(state, name, schedule, t)
        refs = [r for ident in idents for r in state.index.refs(ident) if r[3] == "mentions"]
        takeoff.tags(t, refs, set(allowed))
        counted = sorted({r[1] for r in refs if r[1] in allowed})
        stale = sorted({r[1] for r in refs if r[1] in stale})
    else:
        tid = takeoff.TABLE_OF[what]
        counted = []
        for rel in rels:
            info = state.index.table_info(rel, tid)
            if info is None:
                continue
            if rel not in allowed:
                continue
            rows, cut, total = info
            counted.append(rel)
            if cut:
                of = f" of {total - 1}" if total else ""
                t.notes.append(f"{rel}: its {tid} table was cut at {len(rows) - 1}{of} rows; the count covers those")
            if what == "block":
                paper += takeoff.blocks(t, rel, rows, name, layer)
            elif what == "element":
                takeoff.elements(t, rel, rows, name)
            else:
                takeoff.lengths(t, rel, rows, layer, docs[rel].units if rel in docs else None)
        stale = [rel for rel in stale if state.index.table_info(rel, tid) is not None]
    lines = takeoff.table(t)
    if paper:
        lines.append(
            f"{paper} insert{'s' if paper != 1 else ''} in paper space (title blocks, sheet views) not counted"
        )
    lines += t.notes
    lines.append("counted: " + (_names([rel + _mark(state, rel) for rel in counted]) or "no file"))
    if stale:
        lines.append("left out as not current: " + "; ".join(rel + _mark(state, rel) for rel in stale[:12]))
    if not path and (state.register is None or not enabled("docs")):
        lines.append(
            "which files are current is not known (the document register is off), so every revision is counted;"
            " pass path to count one file"
        )
    if what == "tag":
        lines += _cut_notes(state)
    if not state.finished:
        lines.append(status_line(session))
    if schedule is not None:
        heading, counts, names, notes, _ = schedule
        lines += [heading, *notes]
        if what == "tag":
            lines += takeoff.reconcile_tags(t, counts, names, listed_by_name=bool(name))
        else:
            lines += takeoff.reconcile(t, counts, names)
    return "\n".join(lines)


def _tag_idents(state: KbState, name: str | None, schedule, t: takeoff.Takeoff) -> list[str]:
    """The tags to count: those `name` matches (by prefix with a trailing *), or else the schedule's names."""
    if not name:
        return list(schedule[2].values())
    if not name.endswith("*"):
        return [name]
    found = [i for i in state.index.ref_names(name[:-1]) if takeoff.matches(i, name)]
    keys = {}
    for ident in found:
        keys.setdefault(docfacts.ref_key(ident), ident)
    idents = sorted(keys.values())
    if len(idents) > MAX_TAG_NAMES:
        t.notes.append(f"{len(idents)} tags match {name}; the first {MAX_TAG_NAMES} are counted")
    return idents[:MAX_TAG_NAMES]


def _schedule(session, state: KbState, against: str):
    """(heading, totals per name, names as written, notes, the schedule's file) for
    PATH:TABLE:COLUMN[:QUANTITY_COLUMN]."""
    parts = [p.strip() for p in against.split(":")]
    if len(parts) not in (3, 4) or not all(parts):
        raise _Refusal("against must be PATH:TABLE:COLUMN or PATH:TABLE:COLUMN:QUANTITY_COLUMN")
    rel = _resolve(session, state, parts[0])
    tid, column = parts[1], parts[2]
    quantity = parts[3] if len(parts) == 4 else None
    info = state.index.table_info(rel, tid)
    if info is None:
        raise _Refusal(f"no table {tid} in {rel}; kb_read lists its tables, and kb_table reads a PDF page's tables")
    rows, cut, total = info
    try:
        counts, names, notes = takeoff.scheduled(rows, column, quantity)
    except ValueError as exc:
        raise _Refusal(f"{rel} table {tid}: {exc}") from None
    if cut:
        of = f" of {total - 1}" if total else ""
        notes.append(f"the schedule table was cut at {len(rows) - 1}{of} rows; the reconciliation covers those")
    how = f"quantities in {quantity}" if quantity else "one per row"
    return f"Against {rel}{_mark(state, rel)} table {tid}, column {column}, {how}:", counts, names, notes, rel


def _cut_notes(state: KbState, most: int = 3) -> list[str]:
    """One line per file whose drawing graph was cut, so counts are not taken as complete."""
    cuts = state.index.refs_by_role("cut")
    lines = [f"Counts may be incomplete: {rel}: {context}" for _, _, rel, _, _, context in cuts[:most]]
    if len(cuts) > most:
        lines.append(f"Counts may be incomplete in {len(cuts) - most} more files")
    return lines


def reconcile(session) -> list[str]:
    """What the drawing graph does not close: sheets called out or listed in a drawing index that no file
    defines, and sheets that more than one current file defines."""
    state = _states.get(session)
    if state is None or not enabled("kb"):
        return []
    defined: dict[str, set[str]] = {}
    for key, _, rel, _, _, _ in state.index.refs_by_role("defines"):
        defined.setdefault(key, set()).add(rel)
    kinds: dict[tuple[str, str], list[str]] = {}  # a PDF print and the DXF of one sheet are not two versions
    for key, rels in defined.items():
        for rel in rels:
            kinds.setdefault((key, posixpath.splitext(rel)[1].lower()), []).append(rel)
    numbered = {docfacts.ref_key(n) for rel in state.digests if (n := docfacts.name_number(rel))}
    numbered |= {docfacts.ref_key(f.number) for f in state.facts.values() if f.number}
    lines, seen = [], set()
    # where a file's own definitions were cut, a sheet "defined nowhere" may be defined there
    cut_definitions = any(context.startswith("definitions") for *_, context in state.index.refs_by_role("cut"))
    for role, verb in (("callout", "is called out"), ("listed", "is listed in the drawing index of")):
        for key, ident, rel, part, _, context in state.index.refs_by_role(role):
            if cut_definitions or key in defined or key in numbered or (key, role) in seen:
                continue
            seen.add((key, role))
            where = f"({rel} {part}: {context})" if role == "callout" else rel
            lines.append(f"{ident} {verb} {where} but no project file defines it")
    pdfs = {d.rel for d in state.index.docs() if d.format == "pdf"}
    for rel, f in sorted(state.facts.items()):
        if f.pages_stated and rel in pdfs:
            read = state.index.page_count(rel)
            if (read > 1 and read != f.pages_stated) or 0 < read < f.pages_stated:
                lines.append(f"{rel} says it has {f.pages_stated} pages; {read} were read")
    for (key, _), rels in sorted(kinds.items()):
        current = sorted(rel for rel in rels if not _mark(state, rel))
        if len(current) > 1:
            ident = next(r[0] for r in state.index.refs(key))
            lines.append(f"{ident} is defined by more than one current file: {', '.join(current)}")
    return lines[:MAX_RECONCILE_LINES]


def take_images(session, messages: list[dict] | None = None) -> list[dict]:
    """The page images asked for since the last turn, as content parts for a user message. Older images in
    `messages` become a short note, newest kept first, so the images in the conversation stay under
    MAX_RESIDENT_IMAGE_CHARS."""
    state = _states.get(session)
    if state is None or not state.images:
        return []
    queued, state.images = state.images[:MAX_IMAGES_PER_TURN], state.images[MAX_IMAGES_PER_TURN:]
    parts = []
    for _, _, image in queued:
        try:
            with open(image, "rb") as f:
                data = base64.b64encode(f.read()).decode()
        except OSError:
            continue
        parts.append({"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{data}"}})
    if messages is not None:
        _trim_images(messages, sum(len(p["image_url"]["url"]) for p in parts))
    return parts


def _trim_images(messages: list[dict], incoming: int) -> None:
    used = incoming
    for m in reversed(messages):
        content = m.get("content") if isinstance(m, dict) else None
        if not isinstance(content, list):
            continue
        for n in range(len(content) - 1, -1, -1):
            part = content[n]
            if not (isinstance(part, dict) and part.get("type") == "image_url"):
                continue
            size = len((part.get("image_url") or {}).get("url", ""))
            if used + size > MAX_RESIDENT_IMAGE_CHARS:
                content[n] = {"type": "text", "text": IMAGE_STUB}
            else:
                used += size


def image_token_fix(messages: list[dict]) -> int:
    """What to add to a four-characters-per-token estimate so a base64 image counts as IMAGE_TOKENS."""
    fix = 0
    for m in messages:
        content = m.get("content")
        if not isinstance(content, list):
            continue
        for part in content:
            if isinstance(part, dict) and part.get("type") == "image_url":
                url = (part.get("image_url") or {}).get("url", "")
                if isinstance(url, str) and url.startswith("data:"):
                    fix += IMAGE_TOKENS - len(url) // 4
    return fix


def responses_content(content):
    """A user message's content in the Responses API's form: text and image parts renamed."""
    if not isinstance(content, list):
        return content
    out = []
    for part in content:
        kind = part.get("type") if isinstance(part, dict) else None
        if kind == "text":
            out.append({"type": "input_text", "text": part.get("text", "")})
        elif kind == "image_url":
            out.append({"type": "input_image", "image_url": (part.get("image_url") or {}).get("url", "")})
        else:
            out.append(part)
    return out
