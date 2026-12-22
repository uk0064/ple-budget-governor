"""The source check: identifiers, quotations and numbers in a deliverable that no project file holds.

A model that drafts from notes, or from memory, writes licence numbers, clause numbers, quotations and input
values that look right and are not in any source. Before the trial finishes, the deliverables' text is searched
against the text of every project file (the project index's digests) and the task's instruction, and what is
found nowhere is put to the model: copy it from its source, show its working, or mark it as an assumption. The
harness's own record IDs (R1, K8, D2) found in a deliverable are named too. Matching forgives what copying
changes (dashes, spacing, case, thousands separators, trailing zeros) and nothing else.
"""

import asyncio
import itertools
import re
import sys
import weakref
from dataclasses import dataclass, field

import taskbridge
from ple import trace
from ple.switches import enabled

MAX_IDS, MAX_QUOTES, MAX_NUMBERS = 10, 5, 8
QUOTE_WORDS = 4
CONTEXT = 40
TEXT_CHARS = 400_000  # deliverable text read per file
FILE_EXTENSIONS = (
    ".docx",
    ".xlsx",
    ".pdf",
    ".csv",
    ".md",
    ".txt",
    ".json",
    ".png",
    ".jpg",
    ".dxf",
    ".ifc",
    ".py",
    ".zip",
    ".html",
)
_DASHES = str.maketrans({c: "-" for c in "‐‑‒–—―−"})
_QUOTES = str.maketrans({"“": '"', "”": '"', "‘": "'", "’": "'"})
_TOKEN = re.compile(r"[A-Za-z0-9][A-Za-z0-9._/-]*[A-Za-z0-9]")
_NUMBER_UNIT = re.compile(r"^\d[\d.,]*[A-Za-z/%²³]+\d?$")
_UNIT_POWER = re.compile(r"^[A-Za-z]{1,3}\d$")  # mm2, m3
_CLAUSE = re.compile(r"(?i)\b(?:clause|section|sec\.|§|table|article|art\.)\s*(\d+(?:\.\d+)+)")
_QUOTED = re.compile(r'"([^"\n]{8,400})"')
_NUMBER = re.compile(r"(?<![\w.,/-])(\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+\.\d+|\d+)(?!\d|[\w,]\d|\.\d)")
_HEADING = re.compile(r"[ \t]*#+[ \t]*")  # a markdown heading's marks: the number after them numbers a section
_YEAR = re.compile(r"^(19|20)\d\d$")
_told: "weakref.WeakKeyDictionary" = weakref.WeakKeyDictionary()  # (path, item) already reported, per trial
_corpora: "weakref.WeakKeyDictionary" = weakref.WeakKeyDictionary()  # the index's texts and their corpus


@dataclass
class Claims:
    ids: list[str] = field(default_factory=list)
    quotes: list[str] = field(default_factory=list)
    numbers: list[tuple[str, str]] = field(default_factory=list)  # (number as written, its context)


def _clean(text: str) -> str:
    return (text or "").translate(_DASHES).translate(_QUOTES)


def _norm_text(text: str) -> str:
    return " ".join(_clean(text).casefold().split())


def _key(token: str) -> str:
    return re.sub(r"[^a-z0-9]", "", token.casefold())


def _number_key(number: str) -> str:
    plain = number.replace(",", "")
    if "." in plain:
        plain = plain.rstrip("0").rstrip(".")
    return plain.lstrip("0") or "0"


def _significant(number: str) -> bool:
    plain = number.replace(",", "")
    if "." in plain:
        return True
    return len(plain.lstrip("0")) >= 3 and not _YEAR.match(plain)


def _is_id(token: str) -> bool:
    if not 4 <= len(token) <= 30 or "/" in token or token.lower().endswith(FILE_EXTENSIONS):
        return False
    if not (re.search(r"[A-Za-z]", token) and re.search(r"\d", token)):
        return False
    return not (_NUMBER_UNIT.match(token) or _UNIT_POWER.match(token))


def claims(text: str) -> Claims:
    """What `text` states that a source should hold: identifiers (letters and digits together, and clause
    numbers), quotations of QUOTE_WORDS words or more, and numbers with three significant digits or a decimal
    part, each with its context."""
    text = _clean(text)
    out = Claims()
    seen: set[str] = set()
    for match in _TOKEN.finditer(text):
        token = match.group(0).rstrip(".")
        if _is_id(token) and token not in seen:
            seen.add(token)
            out.ids.append(token)
    for match in _CLAUSE.finditer(text):
        if match.group(1) not in seen:
            seen.add(match.group(1))
            out.ids.append(match.group(1))
    for match in _QUOTED.finditer(text):
        quote = " ".join(match.group(1).split()).strip(" .,;:")
        if len(quote.split()) >= QUOTE_WORDS and quote not in out.quotes:
            out.quotes.append(quote)
    numbers: set[str] = set()
    for match in _NUMBER.finditer(text):
        number = match.group(1)
        if not _significant(number) or number in numbers:
            continue
        if _HEADING.fullmatch(text[text.rfind("\n", 0, match.start()) + 1 : match.start()]):
            continue
        numbers.add(number)
        start, end = max(0, match.start() - CONTEXT), min(len(text), match.end() + CONTEXT)
        out.numbers.append((number, " ".join(text[start:end].split())))
    return out


class Corpus:
    """The text of the project files (and the instruction), searched the way copying changes text."""

    def __init__(self, texts: dict[str, str], unread: int = 0):
        self.unread = unread
        joined = "\n".join(texts.values())
        self.text = _norm_text(joined)
        clean = _clean(joined)
        tokens = [m.group(0).rstrip(".") for m in _TOKEN.finditer(clean)]
        self.keys = {_key(t) for t in tokens}
        for first, second in itertools.pairwise(tokens):  # "AHU 1" written apart
            if first.isalpha() and len(first) <= 5:
                self.keys.add(_key(first + second))
        self.numbers = {_number_key(m.group(1)) for m in _NUMBER.finditer(clean)}
        self.numbers |= {_number_key(m.group(0)) for m in re.finditer(r"\d[\d,]*(?:\.\d+)?", clean)}

    def has_id(self, token: str) -> bool:
        if re.fullmatch(r"\d+(?:\.\d+)+", token):  # a clause number
            return re.search(rf"(?<![\d.]){re.escape(token)}(?![\d]|\.\d)", self.text) is not None
        return _key(token) in self.keys

    def has_quote(self, quote: str) -> bool:
        return _norm_text(quote) in self.text

    def has_number(self, number: str) -> bool:
        return _number_key(number) in self.numbers


def unsourced(found: Claims, corpus: Corpus) -> Claims:
    """The claims no source holds."""
    return Claims(
        ids=[t for t in found.ids if not corpus.has_id(t)],
        quotes=[q for q in found.quotes if not corpus.has_quote(q)],
        numbers=[(n, c) for n, c in found.numbers if not corpus.has_number(n)],
    )


def record_ids(text: str, issued: set[str]) -> list[str]:
    """The harness's record IDs (`issued`) that `text` holds as whole words, in the order it first holds them."""
    out = []
    for match in re.finditer(r"(?<![A-Za-z0-9])([A-Z]{1,3}\d{1,3})(?![A-Za-z0-9])", text or ""):
        if match.group(1) in issued and match.group(1) not in out:
            out.append(match.group(1))
    return out


IDS_LINE = (
    "{file}: not found in any project file{where}: {items}. Copy each from its source; if one comes from a"
    " published standard, name the standard and edition; otherwise mark it as an assumption. Never invent a"
    " number, name, licence, clause or document ID."
)
NUMBERS_LINE = (
    "{file}: {k} of {m} numbers appear in no project file{where}. Inputs (measured values, ratings, catalogue"
    " data) must match their source; results need their working shown. Check: {items}"
)
RECORDS_LINE = "{file}: remove the harness's record IDs ({items}); a reader of the deliverable has no records."


def lines_for(
    file: str, found: Claims, numbers_seen: int, unread: int, numbers_missing: int | None = None
) -> list[str]:
    """The note's lines for one deliverable; `numbers_missing` is how many of its numbers no source holds, when
    `found` lists only some of them."""
    where = f" ({unread} files unread)" if unread else ""
    out = []
    named = found.ids[:MAX_IDS] + [f'"{q}"' for q in found.quotes[:MAX_QUOTES]]
    if named:
        out.append(IDS_LINE.format(file=file, where=where, items="; ".join(named)))
    if found.numbers:
        items = "; ".join(f"{n} (…{c}…)" for n, c in found.numbers[:MAX_NUMBERS])
        k = len(found.numbers) if numbers_missing is None else numbers_missing
        out.append(NUMBERS_LINE.format(file=file, k=k, m=numbers_seen, where=where, items=items))
    return out


async def findings(session, texts: dict[str, str]) -> list[str]:
    """The note's lines for the deliverables' `texts` (path to text): the claims no project file holds and the
    record IDs they carry; empty when `provenance` is off or no project text can be read. Never raises except
    on cancellation."""
    if not enabled("provenance"):
        return []
    try:
        return await _findings(session, texts)
    except taskbridge.Cancelled:
        raise
    except Exception as exc:  # noqa: BLE001 - the check is worth less than the trial
        print(f"ple: source check skipped: {type(exc).__name__}: {exc}", file=sys.stderr, flush=True)
        trace.note(session, "provenance", f"skipped: {type(exc).__name__}: {exc}"[:200])
        return []


def _read(text: str, corpus: Corpus) -> tuple[Claims, Claims]:
    found = claims(text)
    return found, unsourced(found, corpus)


async def _corpus(session, sources: tuple[dict[str, str], int]) -> Corpus:
    """The searchable corpus for the index's texts, built off the event loop and kept while the index gives the
    same texts back."""
    kept = _corpora.get(session)
    if kept is not None and kept[0] is sources:
        return kept[1]
    project, unread = sources
    texts = {**project, "instruction": getattr(session, "instruction", "") or ""}
    corpus = await asyncio.to_thread(Corpus, texts, unread)
    _corpora[session] = (sources, corpus)
    return corpus


async def _findings(session, texts: dict[str, str]) -> list[str]:
    from ple import domain, kb

    sources = await kb.corpus(session)
    if sources is None:
        return []
    project, unread = sources
    if not any(text.strip() for text in project.values()):
        return []  # no project text to check against
    corpus = await _corpus(session, sources)
    issued = domain.record_ids(session)
    told = _told.setdefault(session, set())
    out = []
    for path, text in texts.items():
        text = text[:TEXT_CHARS]
        found, missing = await asyncio.to_thread(_read, text, corpus)
        shown = Claims(  # only what the note shows counts as told: the rest comes up next time
            ids=[t for t in missing.ids if (path, t) not in told][:MAX_IDS],
            quotes=[q for q in missing.quotes if (path, q) not in told][:MAX_QUOTES],
            numbers=[(n, c) for n, c in missing.numbers if (path, n) not in told][:MAX_NUMBERS],
        )
        told |= {(path, t) for t in shown.ids} | {(path, q) for q in shown.quotes}
        told |= {(path, n) for n, _ in shown.numbers}
        out += lines_for(path, shown, len(found.numbers), unread, numbers_missing=len(missing.numbers))
        ids = [i for i in record_ids(text, issued) if (path, "record " + i) not in told and not corpus.has_id(i)]
        told |= {(path, "record " + i) for i in ids}
        if ids:
            out.append(RECORDS_LINE.format(file=path, items=", ".join(ids)))
        trace.note(
            session,
            "provenance",
            f"{path}: ids {len(missing.ids)}/{len(found.ids)}, quotes {len(missing.quotes)}/{len(found.quotes)},"
            f" numbers {len(missing.numbers)}/{len(found.numbers)} unfound, {len(ids)} record ids",
        )
    return out
