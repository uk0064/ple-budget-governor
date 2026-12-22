"""Requirement records: what the work must meet, with a limit in units, and checks of values against it.

The model records each requirement with the `requirement` tool and checks values with `check`. A limit is
parsed into bounds with units and tested on two values of its own before it is kept (its self-test): one that
should pass and one that should fail. A record whose self-test disagrees is marked as needing review. Values
are compared in SI units, so `1.1 ft` meets `>= 12 in`; a bare number takes the limit's unit. The limit
grammar lives in `ple.limits`; its names are imported here for the callers that use them through this module.
"""

import json
import re
from collections.abc import Callable
from dataclasses import dataclass

from ple.docfacts import Facts
from ple.documents import Doc, Register, cited
from ple.limits import Limit, holds, miss, parse_limit, same_limit, self_test, show
from ple.switches import enabled
from ple.units import UnitError, parse_quantity, parse_unit, same_scale

KINDS = ("hard", "soft", "objective")
STATUSES = ("confirmed", "inferred", "assumed", "conflicted", "unknown")
SUPERSEDED = "superseded"  # set by the harness when the source is not current, never by the model
AUTHORITY = {"change": "change document", "standard": "published standard", "other": "project file"}
MAX_FAILING_LINES = 10

_STANDARD = re.compile(
    r"\b(?:AASHTO|ACI|AISC|ANSI|API|ASCE|ASHRAE|ASME|ASTM|AWS|BS|CBC|CSA|EN|Eurocode|IBC|IEC|IEEE|IES|IESNA|IMC|IPC"
    r"|IRC|ISO|NBC|NDS|NEC|NFPA|OSHA|SMACNA|TIA|UFC|UL)\b"
)
_WORD = re.compile(r"[a-z]{3,}")
_STOP = frozenset(
    (
        "the",
        "and",
        "for",
        "with",
        "shall",
        "must",
        "each",
        "all",
        "any",
        "not",
        "from",
        "per",
        "are",
        "has",
        "have",
        "that",
        "this",
        "than",
        "into",
        "onto",
        "upon",
        "over",
        "under",
        "where",
        "when",
        "which",
        "within",
        "without",
        "minimum",
        "maximum",
        "max",
        "min",
        "least",
        "most",
        "limit",
        "value",
        "values",
    )
)
_SOURCE_FILE = re.compile(r"(?:[\w.~-]+/)*[\w~-][\w.~-]*\.[A-Za-z][A-Za-z0-9]{1,4}\b")
_HEADER_UNIT = (
    re.compile(r"\(([^()]+)\)\s*$"),
    re.compile(r"\[([^\[\]]+)\]\s*$"),
    re.compile(r",\s*([^,]+?)\s*$"),
    re.compile(r"[_\s]([^_\s]+)\s*$"),
)


@dataclass
class Requirement:
    id: str
    text: str
    limit: Limit | None
    kind: str
    source: str
    status: str
    where: str
    outcome: str = ""  # "met", "not met", or "" before any check
    checked_at: str = ""  # "given values", or the bound location the values were read from
    failing: str = ""  # from the last check: the first failing value as `label: value`, or the count or sum
    numbers: int = 0  # from the last check: how many values were numbers in the limit's kind of unit
    miss: float = 0.0  # from the last check: how far the failing values miss the limit, relative to it, summed
    authority: str = ""  # the kind of document the source is, or "" when it names no project file or standard
    conflicts: tuple[str, ...] = ()  # ids of requirements that restate this one with another limit
    stated: str = ""  # the status the model gave, which a resolved conflict restores
    superseded_by: str = ""  # "superseded by R3 (why)" once a conflict is settled against this requirement


def _content_words(text: str) -> set[str]:
    words = (w for w in _WORD.findall(text.lower()) if w not in _STOP)
    return {w[:-1] if w.endswith("s") and len(w) > 3 else w for w in words}


content_words = _content_words


_PAGE = re.compile(r"(?i)(?<![\w.])(?:p|pp|pg|page)\.?\s*(\d{1,4})(?![\w.])")


def cited_part(source: str) -> str | None:
    """The page a source names (`p4`, `page 4`, `pg. 4`) as an index part id such as `p4`; None when it names none."""
    m = _PAGE.search(source or "")
    return f"p{int(m.group(1))}" if m else None


def source_files(source: str) -> list[str]:
    """The file names a source cites, in order."""
    return list(dict.fromkeys(_SOURCE_FILE.findall(source or "")))


def unit_from_header(header: str) -> str | None:
    """The unit a column header states, such as `ft` in `Length (ft)` or `length_ft`, or `%` for `pct`; None
    when it states none the unit table knows."""
    for pattern in _HEADER_UNIT:
        if m := pattern.search(header or ""):
            unit = m.group(1).strip()
            unit = "%" if unit.lower() == "pct" else unit
            try:
                parse_unit(unit)
            except UnitError:
                continue
            return unit
    return None


def _arg(value) -> str:
    return "" if value is None else str(value).strip()


def values_of(value) -> list[str]:
    """The values a tool call gives: a list, a JSON list in a string, or one value."""
    if value is None:
        return []
    if isinstance(value, str):
        text = value.strip()
        if text.startswith("["):
            try:
                value = json.loads(text)
            except ValueError:
                return [text]
        else:
            return [text] if text else []
    if not isinstance(value, list):
        value = [value]
    return [str(v).strip() for v in value if v is not None and str(v).strip()]


class Requirements:
    """One trial's requirement records, in the order they were first recorded."""

    def __init__(self, register: Register | None, workdir: str):
        self.register = register
        self.workdir = workdir
        self._items: dict[str, Requirement] = {}
        # given a requirement and the one it restates with another limit, settles which governs and returns the
        # line for the reply; without it both are marked conflicted
        self.on_conflict: Callable[[Requirement, Requirement], str] | None = None

    def get(self, rid: str) -> Requirement | None:
        rid = _arg(rid)
        if rid in self._items:
            return self._items[rid]
        return next((r for key, r in self._items.items() if key.lower() == rid.lower()), None)

    def items(self) -> list[Requirement]:
        return list(self._items.values())

    def _name_only(self, path: str) -> bool:
        """Whether only the file's name or folder says `path` is not current (with `namehint` on)."""
        return enabled("namehint") and path not in self.register.content_flagged()

    def _flag_line(self, path: str, reason: str) -> str:
        if self._name_only(path):
            return (
                f"- source {path}: only its name says it is not current ({reason}); confirm from its title block, a"
                " transmittal or a document listing which version governs, and record that with decide"
            )
        return f"- source {path} looks superseded ({reason})"

    def _source_warnings(self, source: str) -> list[str]:
        if not source or self.register is None:
            return []
        flagged = self.register.flagged()
        warnings, seen = [], set()
        for ref in dict.fromkeys(_SOURCE_FILE.findall(source)):
            doc = self.register.find(ref)
            if doc is None:
                warnings.append(f"- source {ref} is not among the project files")
            elif doc.path in flagged:
                seen.add(doc.path)
                warnings.append(self._flag_line(doc.path, flagged[doc.path]))
        for path, reason in cited(self.register, source):
            if path not in seen:
                warnings.append(self._flag_line(path, reason))
        return warnings

    def record(self, args: dict) -> str:
        """Records or updates one requirement; returns the reply for the model."""
        rid, text = _arg(args.get("id")), _arg(args.get("text"))
        if not rid:
            return "error: id is required"
        if not text:
            return "error: text is required"
        kind = (_arg(args.get("kind")) or "hard").lower()
        if kind not in KINDS:
            return f"error: kind must be one of {', '.join(KINDS)}"
        status = (_arg(args.get("status")) or "confirmed").lower()
        if status not in STATUSES:
            return f"error: status must be one of {', '.join(STATUSES)}"
        stated = status
        limit = None
        if limit_text := _arg(args.get("limit")):
            try:
                limit = parse_limit(limit_text)
            except ValueError as exc:
                return f"error: {exc}"
        existing = self.get(rid)
        rid = existing.id if existing else rid
        tested = ""
        if limit is not None:
            good, bad = self_test(limit)
            tested = f" Self-test: {show(good, limit.unit)} passes, {show(bad, limit.unit)} fails."
            if not (holds(limit, good) and not holds(limit, bad)):
                status = "needs review"
                tested += " The self-test disagrees with the limit, so the record needs review: restate the limit."
        source = _arg(args.get("source"))
        req = Requirement(rid, text, limit, kind, source, status, _arg(args.get("where")), stated=stated)
        req.authority = self._authority(source)
        authority = enabled("authority")
        if authority and self.superseded_source(req):
            req.status = SUPERSEDED
        if existing is not None:
            self._drop_conflicts(existing)
        self._items[rid] = req
        notes = []
        same_as = _arg(args.get("same_as")) if authority else ""
        if same_as:
            other = self.get(same_as)
            if other is None or other is req:
                recorded = ", ".join(r.id for r in self.items() if r is not req) or "none"
                notes.append(f"- same_as {same_as}: no such requirement; recorded: {recorded}")
            else:
                notes.append(self._restates(req, other))
        elif authority and (hint := self._hint(req)):
            notes.append(hint)
        shown = limit.text if limit else "no limit"
        head = f"{'Updated' if existing else 'Recorded'} {rid}: {shown} ({kind}, {req.status}).{tested}"
        return "\n".join([head, *self._source_warnings(source), *notes])

    def _authority(self, source: str) -> str:
        """The kind of document `source` names: a project file's kind from its own content (or its name), else
        "published standard" for a standard's name, else ""."""
        if not source:
            return ""
        if (doc := self._source_doc(source)) is not None:
            kind = self._facts_of(doc).kind
            return AUTHORITY.get(kind, kind)
        return "published standard" if _STANDARD.search(source) else ""

    def _source_doc(self, source: str) -> Doc | None:
        """The first project file `source` names, by path, file name or document number."""
        if not source or self.register is None:
            return None
        refs = [d for ref in _SOURCE_FILE.findall(source) if (d := self.register.find(ref)) is not None]
        return refs[0] if refs else self.register.find(source)

    def _facts_of(self, doc: Doc) -> Facts:
        """What `doc` says about itself, or what its name says when it was not read."""
        facts = self.register.facts_of(doc.path) if self.register is not None else None
        if facts is not None and facts.kind:
            return facts
        return Facts(kind="change" if doc.change_doc else "other", date=doc.date)

    def source_facts(self, req: Requirement) -> Facts | None:
        """What the project file `req`'s source names says about itself; None when it names no project file."""
        doc = self._source_doc(req.source)
        return self._facts_of(doc) if doc is not None else None

    def _drop_conflicts(self, old: Requirement) -> None:
        """Forgets the conflicts of a record being replaced; a partner left with none gets its own status back."""
        for rid in old.conflicts:
            partner = self.get(rid)
            if partner is None:
                continue
            partner.conflicts = tuple(c for c in partner.conflicts if c != old.id)
            if partner.status == "conflicted" and not partner.conflicts:
                partner.status = partner.stated

    def _restates(self, a: Requirement, b: Requirement) -> str:
        """`a` restates `b` from another source: the reply line, after marking a conflict when the limits differ."""
        if a.limit is None or b.limit is None or same_limit(a.limit, b.limit):
            return f"- {a.id} agrees with {b.id}" if a.limit and b.limit else f"- {a.id} restates {b.id}"
        if SUPERSEDED in (a.status, b.status):
            if a.status == b.status:
                return f"- {a.id} and {b.id} disagree, and neither source is current"
            old, new = (a, b) if a.status == SUPERSEDED else (b, a)
            return f"- {old.id}'s source is not current, so {new.id} governs"
        a.conflicts = tuple(dict.fromkeys((*a.conflicts, b.id)))
        b.conflicts = tuple(dict.fromkeys((*b.conflicts, a.id)))
        if self.on_conflict is not None:
            return f"- {self.on_conflict(a, b)}"
        a.status = b.status = "conflicted"
        return (
            f"- {a.id} and {b.id} disagree: {a.limit.text} against {b.limit.text}; both are conflicted until one"
            " governs"
        )

    def _hint(self, req: Requirement) -> str | None:
        """A line naming a requirement `req` may restate with another limit: the same kind of quantity, a different
        limit, and every content word of the shorter text in the longer one. A qualifier only one of them has
        (feeder against total) means two requirements, not one stated twice."""
        mine = _content_words(req.text)
        if req.limit is None or len(mine) < 2:
            return None
        for other in self.items():
            if other is req or other.limit is None or other.limit.dim != req.limit.dim:
                continue
            if other.limit.aggregate != req.limit.aggregate or same_limit(other.limit, req.limit):
                continue
            theirs = _content_words(other.text)
            small, large = sorted((mine, theirs), key=len)
            if len(small) >= 2 and small <= large:
                return (
                    f"- {req.id} may restate {other.id} with another limit; if so, record it again with"
                    f" same_as={other.id}"
                )
        return None

    def conflict_pairs(self) -> list[tuple[str, str]]:
        """Each pair of requirements that restate one another with different limits, once."""
        pairs = {tuple(sorted((r.id, c))) for r in self.items() for c in r.conflicts}
        return sorted(pairs)

    def check_values(self, args: dict) -> str:
        """Checks the values given against a recorded requirement; returns the reply for the model."""
        rid = _arg(args.get("id"))
        if not rid:
            return "error: id is required"
        req = self.get(rid)
        if req is None:
            recorded = ", ".join(r.id for r in self.items()) or "none"
            return f"error: no requirement {rid}; recorded: {recorded}"
        if req.limit is None:
            return f"error: {req.id} has no limit to check"
        values = values_of(args.get("values"))
        if not values:
            return "error: give values to check"
        reply = self.judge(req, [(f"value {n}", v) for n, v in enumerate(values, 1)])
        req.checked_at = "given values"
        return reply

    def judge(self, req: Requirement, values: list[tuple[str, str]], header: str = "", at: str = "") -> str:
        """Judges (label, raw value) pairs against `req`'s limit, sets its outcome and returns the reply. Bare
        numbers take the unit `header` states when it is the limit's kind of unit, else the limit's unit; `at`
        names where the values were read."""
        limit = req.limit
        place = f" at {at}" if at else ""
        head = f"{req.id} {limit.text}"
        unit = unit_from_header(header) or limit.unit
        if parse_unit(unit)[1] != limit.dim:
            unit = limit.unit
        if limit.aggregate == "count":
            n = sum(1 for _, raw in values if str(raw).strip())
            req.outcome = "met" if holds(limit, parse_quantity(n)) else "not met"
            req.failing, req.numbers, req.miss = f"count {n}", n, miss(limit, parse_quantity(n))
            return f"{head}: {req.outcome} (count {n}){place}"
        readable, unreadable = [], []
        for label, raw in values:
            raw = str(raw).strip()
            try:
                q = parse_quantity(raw, unit)
            except UnitError:
                unreadable.append(f"- {label}: not a number ({raw})")
                continue
            if q.dim != limit.dim:
                unreadable.append(f"- {label}: not comparable with {limit.unit or 'a plain number'} ({raw})")
                continue
            if not same_scale(q.unit, limit.unit):
                unreadable.append(
                    f"- {label}: not comparable with {limit.unit} ({raw}): on another temperature scale it may be a"
                    f" difference; give it in {limit.unit}, or a difference as delta_F or delta_C"
                )
                continue
            readable.append((label, raw, q))
        n = len(readable)
        req.numbers = n
        plural = "value" if n == 1 else "values"
        if not readable:
            req.outcome, req.failing, req.miss = "", "", 0.0
            return "\n".join([f"{head}: no values to judge{place}", *unreadable])
        if limit.aggregate == "sum":
            total = readable[0][2]
            for _, _, q in readable[1:]:
                total = total + q
            req.outcome = "met" if holds(limit, total) else "not met"
            req.failing, req.miss = f"sum {show(total, limit.unit)}", miss(limit, total)
            return "\n".join([f"{head}: {req.outcome} ({req.failing} of {n} {plural}){place}", *unreadable])
        failing = [(label, raw) for label, raw, q in readable if not holds(limit, q)]
        req.miss = sum(miss(limit, q) for _, _, q in readable)
        req.outcome = "not met" if failing else "met"
        req.failing = f"{failing[0][0]}: {failing[0][1]}" if failing else ""
        if not failing:
            return "\n".join([f"{head}: met ({n} {plural}){place}", *unreadable])
        lines = [f"{head}: not met ({len(failing)} of {n} {plural}){place}"]
        lines += [f"- {label}: {raw}" for label, raw in failing[:MAX_FAILING_LINES]]
        if len(failing) > MAX_FAILING_LINES:
            lines.append(f"- and {len(failing) - MAX_FAILING_LINES} more")
        return "\n".join(lines + unreadable)

    def superseded_source(self, req: Requirement) -> str | None:
        """The first file `req`'s source names that the register marks as not current."""
        if not req.source or self.register is None:
            return None
        flagged = self.register.flagged()
        for ref in _SOURCE_FILE.findall(req.source):
            if (doc := self.register.find(ref)) is not None and doc.path in flagged and not self._name_only(doc.path):
                return doc.path
        found = [path for path, _ in cited(self.register, req.source) if not self._name_only(path)]
        return found[0] if found else None

    def _not_checked(self, r: Requirement, reasons: bool) -> str:
        if not reasons:
            return "not checked"
        if r.failing:
            return f"not checked ({r.failing})"
        if r.checked_at and r.checked_at != "given values" and r.numbers == 0:
            return f"not checked (no numbers at {r.checked_at})"
        return "not checked"

    def closure(self, checker: bool = True) -> tuple[bool, list[str]]:
        """Whether every hard requirement that still governs passes its check, and why not: each open one with
        its reason. A requirement whose own value stays conflicted or unknown needs review even when it passes.
        Without a `checker` in the task container, a requirement with no limit cannot be checked, so it does not
        hold closure open (unchecked() names it)."""
        open_ = []
        for r in self.items():
            if r.kind != "hard" or r.status == SUPERSEDED:
                continue
            if not checker and r in self.unchecked():
                continue
            if r.status in ("conflicted", "unknown", "needs review"):
                why = (
                    f"conflicted with {', '.join(r.conflicts)}"
                    if r.status == "conflicted" and r.conflicts
                    else r.status
                )
                open_.append(f"{r.id} needs review ({why})")
            elif r.outcome == "not met":
                if r.checked_at.startswith("checker:"):
                    open_.append(f"{r.id} not met ({r.checked_at} {r.failing})".replace(" )", ")"))
                else:
                    open_.append(f"{r.id} not met" + (f" ({r.failing})" if r.failing else ""))
            elif r.outcome != "met":
                open_.append(f"{r.id} not checked")
        return not open_, open_

    def placed(self, most: int = 12) -> str:
        """`Where each requirement is reported:`, the deliverable place of each requirement that still governs and
        is bound to one, then how many are not placed in a deliverable; empty when none governs."""
        governing = [r for r in self.items() if r.status != SUPERSEDED and not r.superseded_by]
        if not governing:
            return ""
        placed = [r for r in governing if r.where]
        rest = len(governing) - len(placed)
        lines = [f"- {r.id} -> {r.where}" for r in placed[:most]]
        if len(placed) > most:
            lines.append(f"- and {len(placed) - most} more placed")
        if rest:
            lines.append(f"- {rest} {'more ' if placed else ''}not placed in a deliverable")
        return "\n".join(["Where each requirement is reported:", *lines])

    def assumptions(self, most: int = 12) -> str:
        """`Assumptions:` and each requirement recorded as assumed, with its limit and source; empty when none."""
        assumed = [r for r in self.items() if "assumed" in (r.status, r.stated)]
        if not assumed:
            return ""
        lines = [
            f"- {r.id} {r.text}" + (f" {r.limit.text}" if r.limit else "") + (f" ({r.source})" if r.source else "")
            for r in assumed[:most]
        ]
        if len(assumed) > most:
            lines.append(f"- and {len(assumed) - most} more")
        return "\n".join(["Assumptions:", *lines])

    def unchecked(self) -> list[Requirement]:
        """Hard requirements that still govern, have no limit and have no outcome: only a checker can close them."""
        return [
            r
            for r in self.items()
            if r.kind == "hard"
            and r.status not in (SUPERSEDED, "conflicted", "unknown", "needs review")
            and r.limit is None
            and not r.outcome
        ]

    def _closure_line(self, most: int = 6, checker: bool = True) -> str:
        closed, open_ = self.closure(checker)
        aside = [] if checker else [r.id for r in self.unchecked()]
        tail = f"; not checkable here (no limit): {', '.join(aside[:most])}" if aside else ""
        tail += f" and {len(aside) - most} more" if len(aside) > most else ""
        if closed:
            every = "every hard requirement with a limit" if aside else "every hard requirement"
            return f"Closed: {every} passes its check{tail}."
        shown = open_[:most] + ([f"and {len(open_) - most} more"] if len(open_) > most else [])
        return f"Not closed: {'; '.join(shown)}{tail}."

    def final_block(self, max_lines: int = 30, reasons: bool = False, checker: bool = True) -> str:
        """Whether the hard requirements are closed, then each one and where it stands, for the final message;
        empty when there are none. With `reasons`, one that is not checked says why, and one that cites a
        superseded document says so."""
        lines = []
        for r in self.items():
            if r.kind != "hard":
                continue
            if r.superseded_by:
                state = r.superseded_by
            elif r.outcome == "met":
                if r.checked_at == "given values":
                    state = "met (checked with given values)"
                elif r.checked_at.startswith("checker:"):
                    state = f"met ({r.checked_at})"
                else:
                    state = f"met, checked at {r.checked_at}" if r.checked_at else "met"
            else:
                state = r.outcome or self._not_checked(r, reasons)
            if reasons and (doc := self.superseded_source(r)):
                state += f"; cites a superseded document ({doc})"
            text = r.text if len(r.text) <= 80 else r.text[:79] + "…"
            limit = f" {r.limit.text}" if r.limit is not None else ""
            source = f" ({r.source})" if r.source else ""
            lines.append(f"- {r.id} {text}{limit}{source}: {state}")
        if not lines:
            return ""
        if len(lines) + 2 > max_lines:
            keep = max_lines - 3
            lines = [*lines[:keep], f"- and {len(lines) - keep} more"]
        head = [self._closure_line(checker=checker)] if enabled("closure") else []
        return "\n".join([*head, "Requirements:", *lines])
