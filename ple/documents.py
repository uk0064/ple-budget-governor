"""The document register: a trial's project files, with what their names and folders say about version and status.

Files whose names differ only by revision, version, date or status words form a family; within a family the
names rank the versions, and the lower ones are older versions of the top one. Folder names such as
`Superseded/` or `archive/` mark everything under them. Change documents (addenda, RFIs, transmittals and the
like) alter other documents and are listed apart, never ranked. A name is only a hint: the model is told to
confirm against title blocks, transmittals and addenda before relying on it.
"""

import posixpath
import re
import shlex
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field

from ple.container import Container
from ple.docfacts import ISSUE_RANK, KIND_RANK, NUMBER, Facts, revision_key

PAGE_BYTES = 90_000  # each listing page stays under the evaluator's 100 KB exec output cap
MAX_PAGES = 20
COMMAND_TIMEOUT_SEC = 30

_REV = re.compile(r"^rev(?P<v>[a-z]{1,2}|\d{1,3})$", re.IGNORECASE)
_REV_NEXT = re.compile(r"^([a-z]{1,2}|\d{1,3})$", re.IGNORECASE)
_VERSION = re.compile(r"^v(\d{1,3})$", re.IGNORECASE)
_DATES = re.compile(
    r"(?<!\d)(?:(?P<iso>(?:19|20)\d{2}-[01]\d-[0-3]\d)|(?P<compact>(?:19|20)\d{2}[01]\d[0-3]\d)|"
    r"(?P<quarter>(?:19|20)\d{2}-Q[1-4]))(?!\d)",
    re.IGNORECASE,
)
_BAD = ("superseded", "cancelled", "canceled", "void")
_DRAFT = ("draft", "prelim", "preliminary", "checkprint")
_GOOD = ("current", "approved", "final")
_STATUS = (*_BAD, *_DRAFT, *_GOOD, "original")
_FOLDER = re.compile(r"^(superseded|archiv|obsolete|void|old)")
_CHANGE = re.compile(
    r"addend|amendment|(?<![a-z])add-?\d|supplement|bulletin|(?<![a-z])asi(?![a-z])|(?<![a-z])rfi|transmittal|"
    r"change.?order|errata",
    re.IGNORECASE,
)
_SPLIT = re.compile(r"[_\-\s.]+")


@dataclass(frozen=True)
class Doc:
    path: str  # relative to the register's root
    family: str
    revision: tuple | None  # ("letter", n) or ("number", n)
    marks: tuple[str, ...]  # status words from the name, and "folder:<word>" from a folder name
    change_doc: bool
    date: str = ""
    version: int | None = None


def _letters(value: str) -> int:
    n = 0
    for ch in value.upper():
        n = n * 26 + ord(ch) - 64
    return n


def _doc(rel: str) -> Doc:
    folder, base = posixpath.split(rel)
    stem, ext = posixpath.splitext(base)
    date = ""
    if m := _DATES.search(stem):
        date = (m.group("iso") or m.group("compact") or m.group("quarter")).replace("-", "").upper()
        stem = stem[: m.start()] + " " + stem[m.end() :]
    tokens = [t for t in _SPLIT.split(stem) if t]
    revision, version, marks, kept = None, None, [], []
    i = 0
    while i < len(tokens):
        tok, low = tokens[i], tokens[i].lower()
        if m := _REV.match(tok):
            revision = _revision(m.group("v"))
        elif low == "rev" and i + 1 < len(tokens) and _REV_NEXT.match(tokens[i + 1]):
            revision = _revision(tokens[i + 1])
            i += 1
        elif m := _VERSION.match(tok):
            version = int(m.group(1))
        elif low in _STATUS:
            marks.append(low)
        elif low != "rev":
            kept.append(low)
        i += 1
    for segment in folder.split("/") if folder else []:
        for word in _SPLIT.split(segment.lower()):
            m = _FOLDER.match(word)
            if m and (m.group(1) != "old" or word in ("old", "older")):
                marks.append("folder:" + ("archive" if m.group(1).startswith("archiv") else m.group(1)))
                break
    family = "_".join(kept) + ext.lower()
    return Doc(rel, family, revision, tuple(dict.fromkeys(marks)), bool(_CHANGE.search(base)), date, version)


def _revision(value: str) -> tuple:
    return ("number", int(value)) if value.isdigit() else ("letter", _letters(value))


def _rank(d: Doc) -> tuple:
    bad = any(m in _BAD or m.startswith("folder:") for m in d.marks)
    draft = any(m in _DRAFT for m in d.marks)
    standing = 2 if any(m in _GOOD for m in d.marks) else 0 if "original" in d.marks else 1
    return (
        not bad,
        not draft,
        standing,
        d.revision[1] if d.revision else -1,
        d.date,
        d.version if d.version is not None else -1,
    )


_FOLDER_ORDER = ("superseded", "void", "obsolete", "archive", "old")


def _reason_mark(d: Doc) -> str | None:
    folders = [m.split(":", 1)[1] for m in d.marks if m.startswith("folder:")]
    for word in _FOLDER_ORDER:
        if word in folders:
            return f"in a folder marked {word}"
    for m in d.marks:
        if m in _BAD or m in _DRAFT:
            return f"marked {m}"
    return None


def _rev_text(rev: tuple | None) -> str | None:
    """A name revision as written: ("letter", 3) is "C", ("number", 2) is "2"."""
    if rev is None:
        return None
    kind, n = rev
    if kind == "number":
        return str(n)
    text = ""
    while n > 0:
        n, r = divmod(n - 1, 26)
        text = chr(65 + r) + text
    return text or None


def _rev_order(value: str) -> tuple[int, int]:
    return (0, int(value)) if value.isdigit() else (1, _letters(value))


_NUMBER_RE = re.compile(rf"(?<![A-Za-z0-9-]){NUMBER}(?![A-Za-z0-9-])")
_REV_WORD = r"(?i:\brev(?:ision)?\b\.?)"
_REV_AFTER = re.compile(rf"^[\s,(]*{_REV_WORD}\s*(?P<r>[A-Z]{{1,2}}|\d{{1,3}})(?![\w-])")
# The active verbs whose direct object a statement takes out of the current set ("superseded" is not one of them).
_ACTIVE = re.compile(r"(?i)\b(?:supersedes?|cancels|voids|withdraws)\b")
# What may stand in a supersession's direct object; any other word ends it ("General Note 5 on S-201" is a value).
_OBJECT = re.compile(
    rf"\s*(?:(?P<num>{NUMBER})(?![A-Za-z0-9-])|{_REV_WORD}\s*(?P<r>[A-Z]{{1,2}}|\d{{1,3}})(?![\w-])"
    r"|(?P<date>\d{4}-\d{2}-\d{2}|\d{1,2}\s+[A-Za-z]+\.?\s+\d{4}|[A-Za-z]+\.?\s+\d{1,2},?\s+\d{4})"
    r"|(?P<sep>,|&|(?i:and)\b)|(?P<word>[A-Za-z][A-Za-z']*\.?))"
)
_OBJECT_WORDS = frozenset(
    [
        "the",
        "previous",
        "earlier",
        "prior",
        "original",
        "all",
        "drawing",
        "drawings",
        "dwg",
        "dwgs",
        "sheet",
        "sheets",
        "document",
        "documents",
        "doc",
        "docs",
        "specification",
        "specifications",
        "spec",
        "specs",
        "issue",
        "issues",
        "edition",
        "letter",
        "memo",
        "memorandum",
        "addendum",
        "report",
        "study",
        "calculation",
        "calculations",
        "copy",
        "version",
        "of",
        "dated",
        "no",
        "no.",
        "number",
        "file",
        "schedule",
    ]
)
_BAD = ("superseded", "void")
MAX_NOTE_STATEMENTS = 6


def _direct_object(after: str) -> tuple[list[tuple[str, str | None]], str | None]:
    """The documents a supersession verb's direct object names, as (number, revision or None), and a revision of
    the stating document's own number ("supersedes Revision 1"); reading stops at the first word that cannot
    stand in a document reference ("and incorporates", "General Note 5")."""
    numbers: list[list] = []
    own, words, pos = None, 0, 0
    while pos < len(after) and len(numbers) < 12:
        m = _OBJECT.match(after, pos)
        if m is None or m.end() == pos:
            break
        pos = m.end()
        if m.group("num"):
            numbers.append([m.group("num"), None])
        elif m.group("r"):
            rev = revision_key(m.group("r"))
            if numbers and numbers[-1][1] is None:
                numbers[-1][1] = rev
            elif not numbers and own is None:
                own = rev
            else:
                break
        elif m.group("word"):
            words += 1
            if m.group("word").lower() not in _OBJECT_WORDS or words > 6:
                break
    return [(n, r) for n, r in numbers], own


def _short(text: str, most: int = 160) -> str:
    text = " ".join(text.split())
    return text if len(text) <= most else text[: most - 1] + "\u2026"


@dataclass
class _Content:
    flags: dict[str, list[str]]  # rel -> why the documents say it is not current
    cleared: dict[str, str]  # rel -> the listing that says this exact revision is current
    unclear: list[str]
    used: set[tuple[str, str]]  # (rel, statement text) that marked another file


@dataclass
class Register:
    root: str
    docs: list[Doc] = field(default_factory=list)
    truncated: int = 0
    facts: dict[str, Facts] = field(default_factory=dict)  # rel -> what the document says about itself
    _view: _Content | None = field(default=None, repr=False)

    def precedence_orders(self) -> list[tuple[str, list[str]]]:
        """Each stated order-of-precedence clause that ranks document kinds: (where, kinds first to last)."""
        flagged = self.flagged()
        return [
            (f"{rel} {st.part}".strip(), order)
            for rel, f in sorted(self.facts.items())
            if f.kind != "standard" and rel not in flagged
            for st in f.statements
            if st.kind == "precedence" and (order := clause_order(st.text))
        ]

    def precedence_clauses(self) -> list[str]:
        """Where the project's own documents (not published codes, not superseded ones) state an order of
        precedence, as "rel part"."""
        flagged = self.flagged()
        return [
            f"{rel} {st.part}".strip()
            for rel, f in sorted(self.facts.items())
            if f.kind != "standard" and rel not in flagged
            for st in f.statements
            if st.kind == "precedence"
        ]

    def add_facts(self, rel: str, facts: Facts) -> None:
        """Takes what a digested document says about itself; later calls for the same file replace it."""
        rel = posixpath.normpath(rel)
        if rel.startswith("..") or rel == ".":
            return
        if rel not in self.facts and all(d.path != rel for d in self.docs):
            self.docs.append(_doc(rel))
        self.facts[rel] = facts
        self._view = None

    def facts_of(self, rel: str) -> Facts | None:
        return self.facts.get(rel)

    def _revision_of(self, rel: str) -> str | None:
        f = self.facts.get(rel)
        if f is not None and f.revision:
            return f.revision
        d = next((d for d in self.docs if d.path == rel), None)
        return revision_key(_rev_text(d.revision)) if d is not None else None

    def _families(self) -> dict[str, list[Doc]]:
        groups: dict[str, list[Doc]] = {}
        for d in self.docs:
            if not d.change_doc:
                groups.setdefault(d.family, []).append(d)
        return {k: v for k, v in groups.items() if len(v) > 1}

    def _ordered(self) -> tuple[dict[str, list[Doc]], list[list[Doc]]]:
        """Families with a clear latest member (latest first), and families whose order the names leave unclear."""
        clear, unclear = {}, []
        for members in self._families().values():
            kinds = {d.revision[0] for d in members if d.revision}
            ranked = sorted(members, key=_rank, reverse=True)
            if len(kinds) > 1 or _rank(ranked[0]) == _rank(ranked[1]):
                unclear.append(sorted(members, key=lambda d: d.path))
            else:
                clear[ranked[0].path] = ranked
        return clear, unclear

    def older(self) -> dict[str, str]:
        """Each older version's path, mapped to the latest version's path in its family."""
        clear, _ = self._ordered()
        return {d.path: latest for latest, ranked in clear.items() for d in ranked[1:]}

    def _name_reasons(self) -> dict[str, list[tuple[str, str]]]:
        """What the names say against each path: ("mark", why) for status and folder marks (drafts count only
        when a later version exists) and ("older", latest path) for an older version."""
        older = self.older()
        found: dict[str, list[tuple[str, str]]] = {}
        for d in self.docs:
            if d.change_doc:
                continue
            reasons = []
            mark = _reason_mark(d)
            draft_only = mark is not None and mark.removeprefix("marked ") in _DRAFT
            if mark and (not draft_only or d.path in older):
                reasons.append(("mark", mark))
            if d.path in older:
                reasons.append(("older", older[d.path]))
            if reasons:
                found[d.path] = reasons
        return found

    def flagged(self) -> dict[str, str]:
        """Paths that are not current, with their reasons joined by "; "."""
        return {rel: "; ".join(reasons) for rel, reasons in self.flag_reasons().items()}

    def flag_reasons(self) -> dict[str, list[str]]:
        """Paths that are not current, with each reason. The documents' own title blocks, transmittals and
        statements come first; name and folder marks count unless a listing says the exact revision is current,
        and a name's version order gives way where both files carry a revision in their title blocks."""
        names = self._name_reasons()
        view = self._content()
        found = {}
        for rel in sorted(set(names) | set(view.flags)):
            reasons = list(view.flags.get(rel, []))
            if rel not in view.flags and rel in view.cleared:
                continue
            for kind, text in names.get(rel, []):
                if kind == "older":
                    mine, theirs = self.facts.get(rel), self.facts.get(text)
                    if mine is not None and theirs is not None and mine.revision and theirs.revision:
                        continue
                    text = f"older version of {text}"
                reasons.append(text)
            if reasons:
                found[rel] = reasons
        return found

    def content_flagged(self) -> set[str]:
        """Paths that the documents' own content marks as not current (not their names alone)."""
        return set(self._content().flags)

    def current(self, rel: str) -> tuple[bool, str]:
        """Whether `rel` is current, and why: the flag's reason, or the listing that confirms it."""
        flagged = self.flagged()
        if rel in flagged:
            return False, flagged[rel]
        return True, self._content().cleared.get(rel, "")

    def unclear(self) -> list[str]:
        return list(self._content().unclear)

    def open_questions(self) -> list[str]:
        """The versions whose current one neither the documents nor their names settle: title blocks that carry
        the same revision or none, and families whose names leave the order unclear and whose content says
        nothing about them."""
        view = self._content()
        found = [u for u in view.unclear if "unclear" in u or "no revision" in u]
        settled = set(view.flags) | set(view.cleared)
        for members in self._ordered()[1]:
            if not any(d.path in settled for d in members):
                found.append(f"{_some(d.path for d in members)}: versions of one document in an unclear order")
        return found

    def _content(self) -> "_Content":
        if self._view is None:
            self._view = self._read_content()
        return self._view

    def _read_content(self) -> "_Content":
        flags: dict[str, list[str]] = {}
        cleared: dict[str, str] = {}
        unclear: list[str] = []
        used: set[tuple[str, str]] = set()
        names = self._name_reasons()

        def mark(rel: str, why: str) -> None:
            if why not in flags.setdefault(rel, []):
                flags[rel].append(why)

        for rel, f in sorted(self.facts.items()):
            if f.status in ("superseded", "void"):
                mark(rel, f"its {f.evidence.get('status', 'title block')} says {f.status}")
        by_number: dict[str, list[str]] = defaultdict(list)
        for rel, f in sorted(self.facts.items()):
            if f.number:
                by_number[f.number.upper()].append(rel)
        senders = [
            (rel, f)
            for rel, f in sorted(self.facts.items())
            if f.listings and rel not in flags and not any(k == "mark" for k, _ in names.get(rel, []))
        ]
        # revisions a sender lists with any status that does not take them out (an unknown status included)
        listed = {(x.number.upper(), x.revision) for _, f in senders for x in f.listings if x.status not in _BAD}

        def later_listed(number: str, rev: str) -> bool:
            return any(
                n == number and r is not None and r.isdigit() == rev.isdigit() and _rev_order(r) > _rev_order(rev)
                for n, r in listed
            )

        for rel, f in senders:
            for x in f.listings:
                targets = [t for t in by_number.get(x.number.upper(), []) if t != rel]
                says = f"{rel} lists {x.number}" + (f" rev {x.revision}" if x.revision else "") + f" as {x.status}"
                if x.revision is not None:
                    exact = [t for t in targets if self._revision_of(t) == x.revision]
                    other_current = any(n == x.number.upper() and r != x.revision for n, r in listed)
                    if (
                        not exact
                        and x.status in ("superseded", "void")
                        and len(targets) == 1
                        and self._revision_of(targets[0]) is None
                        and not other_current
                    ):  # the only file with the number, and it does not say which revision it is
                        mark(targets[0], f"{says} (the file states no revision)")
                    targets = exact
                elif len(targets) != 1:
                    continue
                for t in targets:
                    if x.status in ("superseded", "void"):
                        mark(t, says)
                    elif (
                        x.status is not None
                        and x.revision is not None
                        and not later_listed(x.number.upper(), x.revision)
                    ):
                        cleared.setdefault(t, says)  # a listing older than another listing clears nothing
        for rel, f in sorted(self.facts.items()):
            if rel in flags or (rel in names and rel not in cleared) or f.kind == "standard":
                continue
            for s in f.statements:
                if s.kind != "supersedes":
                    continue
                for t in self._statement_targets(rel, f, s.text, by_number):
                    t_facts = self.facts.get(t)
                    if (
                        t_facts is not None
                        and t_facts.number
                        and (t_facts.number.upper(), self._revision_of(t)) in listed
                    ):
                        continue  # a sender lists this exact revision; the statement is read too loosely to undo that
                    mark(t, f"{rel} {s.part} says: {_short(s.text)}")
                    used.add((rel, s.text))
        groups: dict[tuple[str, str, str], list[str]] = defaultdict(list)
        for rel, f in sorted(self.facts.items()):
            if f.number:  # one family: the same number, file type and kind of document
                groups[(f.number.upper(), posixpath.splitext(rel)[1].lower(), f.kind)].append(rel)
            name_rev = None
            d = next((d for d in self.docs if d.path == rel), None)
            if d is not None:
                name_rev = revision_key(_rev_text(d.revision))
            if f.revision and name_rev and name_rev != f.revision:
                unclear.append(
                    f"{rel}: its name says rev {name_rev}, its title block says rev {f.revision}; the title block is used"
                )
        for _, rels in sorted(groups.items()):
            if len(rels) < 2:
                continue
            revs = {r: self._revision_of(r) for r in rels}
            known = {r: v for r, v in revs.items() if v is not None}
            if not known:
                continue
            number = self.facts[rels[0]].number
            if len({v.isdigit() for v in known.values()}) > 1:
                shown = ", ".join(f"{r} (rev {v})" for r, v in known.items())
                unclear.append(f"{number}: revisions of different kinds in {shown}; the order is unclear")
                continue
            top = max(_rev_order(v) for v in known.values())
            latest = [r for r, v in known.items() if _rev_order(v) == top]
            if len(latest) > 1:
                unclear.append(
                    f"{number}: {', '.join(latest)} all carry rev {known[latest[0]]}; which is current is unclear"
                )
                continue
            for r, v in known.items():
                if r != latest[0]:
                    mark(r, f"older revision of {number} (rev {v}; rev {known[latest[0]]} is {latest[0]})")
            for r in rels:
                if revs[r] is None:
                    unclear.append(f"{r} carries {number} with no revision; {latest[0]} is rev {known[latest[0]]}")
        return _Content(flags, cleared, unclear, used)

    def _statement_targets(self, rel: str, f: Facts, text: str, by_number: dict[str, list[str]]) -> list[str]:
        """The files a statement in `rel` supersedes: the direct object of an active "supersedes", "cancels",
        "voids" or "withdraws" (a revision of its own number, or other numbers with the revision named or the only
        file with that number). "Superseded by", a superseded value, or a note on a sheet mark nothing."""
        targets = []
        for verb in _ACTIVE.finditer(text):
            numbers, own = _direct_object(text[verb.end() :])
            if own is not None and f.number and own != f.revision:
                targets += [t for t in by_number.get(f.number.upper(), []) if t != rel and self._revision_of(t) == own]
            for number, rev in numbers:
                if f.number and number.upper() == f.number.upper():
                    continue
                candidates = [t for t in by_number.get(number.upper(), []) if t != rel]
                if rev is not None:
                    targets += [t for t in candidates if self._revision_of(t) == rev]
                elif len(candidates) == 1:
                    targets += candidates
        return list(dict.fromkeys(targets))

    def content_note(self, max_lines: int = 30) -> str:
        """What the documents themselves say about which are current, for the model; empty when they say nothing."""
        if not self.facts:
            return ""
        view = self._content()
        names = self._name_reasons()
        lines = []
        for rel in sorted(view.flags):
            lines.append(f"- {rel}: not current ({'; '.join(view.flags[rel])})")
        for rel, why in sorted(view.cleared.items()):
            if rel in names and rel not in view.flags:
                lines.append(f"- {rel}: current ({why}), though its name or folder says otherwise")
        lines += [f"- {u}" for u in view.unclear]
        shown = 0
        own = {rel: f for rel, f in sorted(self.facts.items()) if f.kind != "standard"}  # a code's own history
        for rel, f in own.items():
            for s in f.statements:
                if s.kind == "precedence" and shown < 3:
                    lines.append(f"- Order of precedence stated in {rel} {s.part}: {_short(s.text, 240)}")
                    shown += 1
        flagged = self.flagged()
        loose = 0
        for rel, f in own.items():
            if rel in flagged:
                continue
            for s in f.statements:
                if s.kind == "supersedes" and (rel, s.text) not in view.used and loose < MAX_NOTE_STATEMENTS:
                    lines.append(f"- {rel} {s.part}: {_short(s.text)}")
                    loose += 1
        if not lines:
            return ""
        if len(lines) > max_lines:
            lines = [*lines[: max_lines - 1], f"- and {len(lines) - max_lines + 1} more"]
        head = (
            "What the documents themselves say (title blocks, transmittals, supersession statements); values come"
            " from current documents only:"
        )
        return "\n".join([head, *lines])

    def find(self, ref: str) -> Doc | None:
        """The document `ref` names: an absolute path under the root, a root-relative path, or a unique basename."""
        ref = ref.strip()
        if ref.startswith("/"):
            ref = posixpath.relpath(posixpath.normpath(ref), self.root)
        ref = posixpath.normpath(ref) if ref else ref
        for d in self.docs:
            if d.path == ref:
                return d
        for d in self.docs:
            if d.path.lower() == ref.lower():
                return d
        base = posixpath.basename(ref).lower()
        hits = [d for d in self.docs if posixpath.basename(d.path).lower() == base]
        if len(hits) == 1:
            return hits[0]
        return self._find_number(ref) if not hits else None

    def _find_number(self, ref: str) -> Doc | None:
        """The document a number names ("A-101 Rev C", or "A-101" for its one current file)."""
        m = _NUMBER_RE.search(ref)
        if m is None:
            return None
        number = m.group(0).upper()
        rels = [rel for rel, f in self.facts.items() if f.number and f.number.upper() == number]
        if r := _REV_AFTER.match(ref[m.end() :]):
            rev = revision_key(r.group("r"))
            rels = [rel for rel in rels if self._revision_of(rel) == rev]
        elif len(rels) > 1:
            flagged = self.flagged()
            rels = [rel for rel in rels if rel not in flagged]
        if len(rels) != 1:
            return None
        return next((d for d in self.docs if d.path == rels[0]), None)

    def note(self, max_lines: int = 40, max_chars: int = 4000) -> str:
        """What the names say, for the model at intake; empty when they say nothing worth reading."""
        clear, unclear = self._ordered()
        listed = set()
        versions = []
        for latest, ranked in sorted(clear.items()):
            older = _some(d.path for d in ranked[1:])
            versions.append(f"- {latest}: latest of {len(ranked)} versions (older: {older})")
            listed.update(d.path for d in ranked)
        for members in unclear:
            versions.append(
                f"- {_some(d.path for d in members)}: versions of one document; the names leave the order unclear"
            )
            listed.update(d.path for d in members)
        for d in sorted(self.docs, key=lambda d: d.path):
            if d.path not in listed and not d.change_doc and (mark := _reason_mark(d)):
                versions.append(f"- {d.path}: {mark}")
        changes = [f"- {d.path}" for d in sorted(self.docs, key=lambda d: d.path) if d.change_doc]
        if not versions and not changes:
            return ""
        more = f", first {len(self.docs)} listed" if self.truncated else ""
        lines = [f"Project files: {len(self.docs) + self.truncated} under {self.root}{more}."]
        if versions:
            lines.append(
                "Versions and status marks in file and folder names (a name is only a hint: confirm against title "
                "blocks, transmittals and addenda):"
            )
            lines += versions
        if changes:
            lines.append("Documents that change other documents (read them before relying on what they change):")
            lines += changes
        keep, size = 0, 0
        while keep < len(lines) and keep < max_lines - 1 and size + len(lines[keep]) + 1 <= max_chars - 40:
            size += len(lines[keep]) + 1
            keep += 1
        if keep < len(lines):
            hidden = sum(1 for line in lines[keep:] if line.startswith("- "))
            lines = [*lines[:keep], f"- and {hidden} more"]
        return "\n".join(lines)


def _some(paths, shown: int = 5) -> str:
    """Up to `shown` paths, then how many more."""
    paths = list(paths)
    more = f" and {len(paths) - shown} more" if len(paths) > shown else ""
    return ", ".join(paths[:shown]) + more


def build(root: str, paths: list[str], truncated: int = 0) -> Register:
    """The register of `paths` (absolute, under `root`)."""
    root = posixpath.normpath(root)
    docs = []
    for p in paths:
        rel = posixpath.relpath(posixpath.normpath(p), root)
        if rel.startswith("..") or rel == ".":
            continue
        docs.append(_doc(rel))
    return Register(root, docs, truncated)


def cited(register: Register, text: str) -> list[tuple[str, str]]:
    """Flagged documents that `text` cites, with the reason: by file name, or by document number and revision
    ("A-101 Rev A"), or by number alone when no current file has that number. A name shared with a current file
    is ambiguous and left out."""
    low = text.lower()
    flagged = register.flagged()
    current = {posixpath.basename(d.path).lower() for d in register.docs if d.path not in flagged}
    found = {}
    for path, reason in sorted(flagged.items()):
        base = posixpath.basename(path).lower()
        if base not in current and re.search(rf"(?<![\w.-]){re.escape(base)}(?![\w-])", low):
            found[path] = reason
            continue
        f = register.facts.get(path)
        if f is None or not f.number:
            continue
        number = re.escape(f.number)
        rev = register._revision_of(path)
        gap = rf"(?:(?!{_REV_WORD}|[A-Z][A-Z0-9]*[-.][A-Z0-9]).){{0,60}}?"
        if rev and re.search(rf"(?<![\w-]){number}(?![\w-]){gap}{_REV_WORD}\s*{re.escape(rev)}(?![\w-])", text):
            found[path] = reason
            continue
        same = [r for r, g in register.facts.items() if g.number and g.number.upper() == f.number.upper()]
        if all(r in flagged for r in same) and re.search(rf"(?<![\w-]){number}(?![\w-])", text):
            found[path] = reason
    return sorted(found.items())


_CLAUSE_KINDS = (
    ("change", r"addend\w*|amendments?|bulletins?|rfi(?: responses?)?|transmittals?|change orders?"),
    ("specification", r"specifications?|specs?"),
    ("criteria", r"(?:design )?criteria|basis of design"),
    ("drawing", r"drawings?|sheets?"),
    ("model", r"models?"),
    ("schedule", r"schedules?"),
    ("calculation", r"calculations?|calcs?"),
    ("report", r"reports?"),
    ("correspondence", r"correspondence|letters?|memos?|e-?mails?"),
)
_CLAUSE_WORD = re.compile("|".join(f"(?P<{kind}>\\b(?:{words})\\b)" for kind, words in _CLAUSE_KINDS), re.IGNORECASE)
_GOVERNS = re.compile(r"\b(?:shall|will|to)\s+(?:govern|prevail|take precedence)|\btakes?\s+precedence", re.IGNORECASE)
# "the more stringent requirement governs" ranks requirements, not documents
_BY_MERIT = re.compile(
    r"\b(?:more\s+(?:stringent|restrictive|conservative|onerous|severe)|stricter|strictest|most\s+stringent|"
    r"greater|greatest|higher\s+quality|better\s+quality)\b",
    re.IGNORECASE,
)


def clause_order(text: str) -> list[str]:
    """The document kinds an order-of-precedence clause ranks, first to last; empty when it names fewer than two.
    A clause that says one kind governs ("the specifications shall govern") puts that kind first; a list puts
    them in the order it names them. A clause that ranks by merit ("the more stringent shall govern") or that
    names several governing pairs gives no order."""
    text = text or ""
    verbs = list(_GOVERNS.finditer(text))
    if _BY_MERIT.search(text) or len(verbs) > 1:  # ranks by merit, or several pairs whose order a parse can't trust
        return []
    found = [(m.start(), m.lastgroup) for m in _CLAUSE_WORD.finditer(text)]
    order = list(dict.fromkeys(kind for _, kind in found))
    verb = verbs[0] if verbs else None
    if verb is not None:
        before = [kind for at, kind in found if at < verb.start()]
        if before:
            order.remove(before[-1])
            order.insert(0, before[-1])
    return order if len(order) >= 2 else []


def precedence(a: Facts, b: Facts) -> tuple[int, str]:
    """Which of two sources governs where they disagree: 1 for `a`, -1 for `b`, 0 for no order; and why.

    The order: change documents (addenda, RFI responses, transmittals), then specifications and criteria, then
    drawings, models and schedules, then calculations and reports, then correspondence; within one rank, a
    higher issue status, then the later date. The task instruction and any order-of-precedence clause the
    project states come before this order; `Register.content_note` shows those clauses.
    """
    ka, kb = KIND_RANK.get(a.kind, 0), KIND_RANK.get(b.kind, 0)
    if ka != kb:
        win, lose = (a, b) if ka > kb else (b, a)
        return (1 if ka > kb else -1), f"{win.kind} before {lose.kind}"
    ia, ib = ISSUE_RANK.get(a.status or "", -1), ISSUE_RANK.get(b.status or "", -1)
    if ia >= 0 and ib >= 0 and ia != ib:
        win, lose = (a, b) if ia > ib else (b, a)
        return (1 if ia > ib else -1), f"{win.status} beats {lose.status}"
    if a.date and b.date and a.date != b.date:
        later, earlier = max(a.date, b.date), min(a.date, b.date)
        return (1 if a.date > b.date else -1), f"later date ({later} after {earlier})"
    return 0, f"no order between two {a.kind} documents of the same status and date"


_PAGE_RE = re.compile(r"^#page (\d+) (\d+)$")


async def scan(c: Container, root: str, exclude: Iterable[str], max_files: int = 3000) -> Register:
    """Lists the files under `root` (skipping hidden ones, caches and the `exclude` paths) and builds the register.

    The listing is read in pages so that no page exceeds the exec output cap; a root that cannot be listed gives
    an empty register. Container errors propagate.
    """
    root = posixpath.normpath(root)
    prune = ["-name '.*'", "-name __pycache__", "-name node_modules"]
    for path in exclude:
        rel = posixpath.relpath(posixpath.normpath(path), root)
        if not rel.startswith("..") and rel != ".":
            prune.append(f"-path {shlex.quote('./' + rel)}")
    listing = (
        f"cd -- {shlex.quote(root)} 2>/dev/null || exit 3; "
        f"find . -mindepth 1 \\( {' -o '.join(prune)} \\) -prune -o -type f -print 2>/dev/null"
    )
    paths: list[str] = []
    start, total = 0, 0
    for _ in range(MAX_PAGES):
        page = (
            f"{listing} | awk -v a={start} -v m={max_files} -v cap={PAGE_BYTES} "
            "'NR>a && NR<=m && !stop { if (n + length($0) + 1 > cap) stop = 1; "
            'else { print; n += length($0) + 1; last = NR } } END { print "#page " (last ? last : a) " " NR }\''
        )
        result = await c.exec(page, COMMAND_TIMEOUT_SEC)
        lines = (result.get("output") or "").splitlines()
        marker = _PAGE_RE.match(lines[-1]) if lines else None
        if not marker:
            break
        last, total = int(marker.group(1)), int(marker.group(2))
        paths += [posixpath.join(root, line[2:]) for line in lines[:-1] if line.startswith("./")]
        if last <= start or last >= min(total, max_files):
            break
        start = last
    return build(root, paths, max(total - max_files, 0))
