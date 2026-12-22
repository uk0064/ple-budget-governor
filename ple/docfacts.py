"""What a project document says about itself, read from its digest.

A document's number, revision, date and issue status come from its title lines: the first and last lines of its
first page (or the text of a drawing), and any `SHEET <number>` line. A status counts only where it stands alone
in a title block segment or a stamp, so a current document that says it supersedes an older one is not read as
superseded. Sentences that supersede documents or set an order of precedence are kept as statements, and a
transmittal or register lists documents with their revision and status.
"""

import posixpath
import re
from dataclasses import dataclass, field

STATUSES = (
    "superseded",
    "void",
    "for construction",
    "for review",
    "for bid",
    "for permit",
    "preliminary",
    "for information",
    "approved",
    "final",
    "current",
)
ISSUE_RANK = {
    "for construction": 5,
    "approved": 4,
    "final": 4,
    "for bid": 3,
    "for permit": 3,
    "current": 3,
    "for review": 2,
    "preliminary": 1,
    "for information": 0,
}
KINDS = (
    "change",
    "specification",
    "criteria",
    "drawing",
    "model",
    "schedule",
    "calculation",
    "report",
    "correspondence",
    "standard",
    "other",
)
KIND_RANK = {
    "change": 5,
    "specification": 4,
    "criteria": 4,
    "drawing": 3,
    "model": 3,
    "schedule": 3,
    "calculation": 2,
    "report": 2,
    "correspondence": 1,
    "standard": 0,
    "other": 0,
}
MAX_HEAD_LINES = 400
MAX_STATEMENTS = 10  # of each kind
MAX_STATEMENT_CHARS = 300
MAX_LISTING_LINES = 5_000

# A document or sheet number: capitals and digits in groups joined by hyphens or dots, with at least one digit.
NUMBER = r"[A-Z][A-Z0-9]*(?:[-.][A-Z0-9]+)+"
_NUMBER = re.compile(rf"(?<![A-Za-z0-9-]){NUMBER}(?![A-Za-z0-9-])")
# A title-block line that names its sheet starts with the word; a body sentence that mentions a sheet does not.
_SHEET = re.compile(r"^(?i:sheet)\s+(?i:no\.?\s*)?[:#]?\s*(?P<s>[A-Z]{1,3}-?\d{1,3}(?:\.\d{1,2})?[A-Z]?)(?![\w-])")
_REVISION = re.compile(r"(?i:\brev(?:ision)?\b\.?)\s*(?i:no\.?\s*)?[:#]?\s*(?P<r>[A-Z]{1,2}|\d{1,3})(?![\w-])")
# Title-block column headers that follow "REV" but are not revisions ("REV NO", "REV BY").
_NOT_REVISIONS = frozenset(["NO", "BY", "OF", "IS", "TO", "IN", "ON", "AT", "AS", "OR", "AN", "DT", "DE"])
_MONTHS = {
    m: n
    for n, names in enumerate(
        [
            ("jan", "january"),
            ("feb", "february"),
            ("mar", "march"),
            ("apr", "april"),
            ("may",),
            ("jun", "june"),
            ("jul", "july"),
            ("aug", "august"),
            ("sep", "sept", "september"),
            ("oct", "october"),
            ("nov", "november"),
            ("dec", "december"),
        ],
        start=1,
    )
    for m in names
}
_MONTH = "|".join(sorted(_MONTHS, key=len, reverse=True))
_DATE = re.compile(
    rf"(?<!\d)(?P<y>\d{{4}})-(?P<m>\d{{2}})-(?P<d>\d{{2}})(?!\d)"
    rf"|(?<!\d)(?P<d2>\d{{1,2}})\s+(?P<m2>{_MONTH})\.?,?\s+(?P<y2>\d{{4}})(?!\d)"
    rf"|\b(?P<m3>{_MONTH})\.?\s+(?P<d3>\d{{1,2}}),?\s+(?P<y3>\d{{4}})(?!\d)",
    re.IGNORECASE,
)
_PHRASES = [
    (r"not for construction", "preliminary"),
    (r"(?:issued |approved )?for construction|construction (?:issue|set)", "for construction"),
    (r"(?:issued )?for (?:review|comment|coordination)", "for review"),
    (r"(?:issued )?for (?:bid|bidding|tender)|bid set", "for bid"),
    (r"(?:issued )?for permit|permit set", "for permit"),
    (r"preliminary|draft|check ?print", "preliminary"),
    (r"(?:issued )?for information(?: only)?|for reference only|information only", "for information"),
    (r"approved", "approved"),
    (r"final(?: report| issue)?", "final"),
    (r"superseded", "superseded"),
    (r"void|voided|cancell?ed|withdrawn", "void"),
]
_STAMP = re.compile(
    r"^(?:status|issue)?\s*[:\-\u2013]?\s*(?P<p>"
    + "|".join(p for p, _ in _PHRASES)
    + r")(?:\s*[-\u2013\u2014:]\s*(?:archive only|do not use|for record(?: only)?|not for use|record copy))?\W*$",
    re.IGNORECASE,
)
# A listed document's status: past participles only ("supersedes rev C" says what the row's revision replaces).
_LISTING_BAD = [
    (r"\bsuperseded\b|\bnot current\b|\bobsolete\b", "superseded"),
    (r"\bvoid(?:ed)?\b|\bcancell?ed\b|\bwithdrawn\b", "void"),
]
_LISTING_GOOD = [
    (r"not for construction", "preliminary"),
    (r"for construction|construction issue|\bifc\b", "for construction"),
    (r"for (?:review|comment|coordination)|\bifr\b", "for review"),
    (r"for (?:bid|bidding|tender)|\bifb\b", "for bid"),
    (r"for permit|\bifp\b", "for permit"),
    (r"prelim|draft", "preliminary"),
    (r"for information|information only|for reference", "for information"),
    (r"approved", "approved"),
    (r"\bfinal\b", "final"),
    (r"\bissued\b|\bcurrent\b|\bactive\b|\blatest\b", "current"),
]
# A bare VOID is a drafting label (a slab opening); a stamp says more.
_VOID_STAMP = re.compile(r"(?i)voided|cancell?ed|withdrawn|do not use|not for use|archive only|for record|record copy")
_SEGMENTS = re.compile(r"\s*(?:\u00b7|\||;|\s{3,})\s*")
_CLAUSE_WORDS = re.compile(r"(?i)\b(?:supersed\w*|replac\w*|cancels|voids|withdraws)\b")
SUPERSEDES = re.compile(
    r"(?i)\bsupersed\w*|\b(?:cancels|voids|withdraws)\s+(?:the\s+)?(?:previous|earlier|prior|revision|rev\b|issue|"
    r"edition|document|drawing|sheet|addendum|letter|memo|specification|section|[A-Z]{1,5}[- ]?\d)"
)
# Upper-case stamps that say the document itself is superseded: "SUPERSEDED BY REVISION 2", "Rev 0 (SUPERSEDED)".
_OWN_STAMP = re.compile(
    r"^(?:SUPERSEDED|VOID|CANCELL?ED|WITHDRAWN)\s+BY\b|\((?P<w>SUPERSEDED|VOID|CANCELL?ED|WITHDRAWN)\)"
)
_PRECEDENCE = re.compile(
    r"(?i)order of precedence|\btakes? precedence|in (?:the )?(?:event|case) of (?:a |any )?"
    r"(?:conflict|discrepanc|inconsistenc)|\bshall (?:govern|prevail)"
)
_SENTENCES = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9(\"])|(?<=;)\s+|\s\u00b7\s|\s\|\s")
_DXF_SUFFIX = re.compile(r"\s*\[[^\[\]]*@\s*-?[\d.]+\s*,\s*-?[\d.]+\]\s*$")
_CHANGE_NAME = re.compile(
    r"addend|amendment|(?<![a-z])add-?\d|bulletin|(?<![a-z])asi(?![a-z])|(?<![a-z])rfi|transmittal|"
    r"change.?order|errata|(?:document|drawing|issue|sheet)[ _-]?(?:register|list|log|index)",
    re.IGNORECASE,
)
_CHANGE_TEXT = re.compile(
    r"\baddendum\b|\bamendment\b|request for information|\brfi\b|\btransmittal\b|\bbulletin\b|change order|"
    r"supplemental instruction|\berrata\b|(?:document|drawing|issue|sheet) (?:register|list|log|index)",
    re.IGNORECASE,
)
_ROW = re.compile(
    rf"^(?:\d{{1,3}}[.)]?\s+)?(?P<num>{NUMBER})\s+(?P<title>.*?)\s+(?:(?i:rev(?:ision)?\.?)\s*)?"
    r"(?P<rev>[A-Z]{1,2}|\d{1,3}|\d{4}-\d{2})\s+(?P<date>\d{4}-\d{2}-\d{2})\s+(?P<status>\S.*)$"
)
_PAGES = re.compile(r"(?i:\b(?:page|sheet))\s+\d+\s+(?i:of)\s+(?P<n>\d+)\b")
_HEADERS = {
    "number": re.compile(
        r"^(?:doc(?:ument)?|dwg|drawing|sheet|number|no\.?)(?:\s*(?:no\.?|number|#|id))?$", re.IGNORECASE
    ),
    "revision": re.compile(r"^(?:rev(?:ision)?\.?|issue)$", re.IGNORECASE),
    "date": re.compile(r"date", re.IGNORECASE),
    "status": re.compile(r"status|purpose|remarks|action", re.IGNORECASE),
}
_SCALE_RATIO = re.compile(r"(?<![\d/])(?P<a>\d+)\s*:\s*(?P<b>\d+)(?!\d)")
_SCALE_ARCH = re.compile(
    r"(?P<num>\d+\s+\d+/\d+|\d+/\d+|\d+(?:\.\d+)?)\s*\"\s*=\s*(?P<ft>\d+)\s*'\s*(?:-?\s*(?P<inch>\d+)\s*\")?"
)


@dataclass(frozen=True)
class Statement:
    kind: str  # "supersedes" or "precedence"
    part: str
    text: str


@dataclass(frozen=True)
class Listing:
    number: str
    revision: str | None
    date: str
    status: str | None
    part: str
    text: str


@dataclass(frozen=True, eq=False)
class Facts:
    number: str | None = None
    revision: str | None = None
    date: str = ""
    status: str | None = None
    kind: str = "other"
    statements: tuple[Statement, ...] = ()
    listings: tuple[Listing, ...] = ()
    sheets: tuple[str, ...] = ()
    pages_stated: int | None = None
    evidence: dict[str, str] = field(default_factory=dict)


def revision_key(value: str | None) -> str | None:
    """A revision as compared: upper-case letters, or a number without leading zeros."""
    if value is None:
        return None
    value = value.strip()
    if not value:
        return None
    return str(int(value)) if value.isdigit() else value.upper()


def _iso(m: re.Match) -> str:
    if m.group("y"):
        y, mo, d = int(m.group("y")), int(m.group("m")), int(m.group("d"))
    elif m.group("y2"):
        y, mo, d = int(m.group("y2")), _MONTHS[m.group("m2").lower()], int(m.group("d2"))
    else:
        y, mo, d = int(m.group("y3")), _MONTHS[m.group("m3").lower()], int(m.group("d3"))
    if not (1 <= mo <= 12 and 1 <= d <= 31):
        return ""
    return f"{y:04d}-{mo:02d}-{d:02d}"


def _clean(line: str) -> str:
    return _DXF_SUFFIX.sub("", line).strip()


def _head(digest: dict) -> tuple[str, list[str]]:
    """The first page's part id and its non-empty lines; a drawing's text counts as one page."""
    parts = digest.get("parts") or []
    if not parts:
        return "", []
    if digest.get("format") == "dxf":
        chosen = [p for p in parts if str(p.get("id", "")).startswith("text")] or parts[:1]
    else:
        chosen = parts[:1]
    lines = []
    for part in chosen:
        for raw in str(part.get("text", "")).splitlines():
            if line := _clean(raw):
                lines.append(line)
                if len(lines) >= MAX_HEAD_LINES:
                    break
    return str(chosen[0].get("id", "")), lines


def _title_lines(lines: list[str]) -> list[str]:
    picked = list(dict.fromkeys(lines[:6] + lines[-20:] + [x for x in lines if _SHEET.search(x)]))
    return picked


def _keep_segments(line: str) -> str:
    """The line without its segments that supersede or replace something (they name other revisions and dates)."""
    return " \u00b7 ".join(s for s in _SEGMENTS.split(line) if s and not _CLAUSE_WORDS.search(s))


def _revision_in(line: str) -> str | None:
    for m in _REVISION.finditer(line):
        if m.group("r").upper() not in _NOT_REVISIONS:
            return revision_key(m.group("r"))
    return None


def _status_of(title: list[str], revision: str | None) -> str | None:
    """The document's own status, from its title lines and stamps; table rows (cells joined by "|") never count."""
    found = []
    for line in title:
        if "|" in line:
            continue
        if m := _OWN_STAMP.search(line):
            # "(SUPERSEDED)" after a revision is a revision-block row unless it names this revision and no date
            named = _revision_in(line)
            if not m.group("w") or (not _DATE.search(line) and (named is None or named == revision)):
                word = (m.group("w") or m.group(0).split()[0]).upper()
                found.append("superseded" if word == "SUPERSEDED" else "void")
        for segment in _SEGMENTS.split(line):
            segment = segment.strip()
            if len(segment) > 60:
                continue
            m = _STAMP.match(segment)
            if m:
                phrase = m.group("p").lower()
                status = next(s for p, s in _PHRASES if re.fullmatch(p, phrase, re.IGNORECASE))
                if status == "void" and not _VOID_STAMP.search(segment):
                    continue
                found.append(status)
    for bad in ("superseded", "void"):
        if bad in found:
            return bad
    return found[0] if found else None


def _listing_status(text: str) -> str | None:
    """A listed document's status; a positive one wins where the cell also names another revision as superseded
    ("current; rev B superseded")."""
    bad = next((s for p, s in _LISTING_BAD if re.search(p, text, re.IGNORECASE)), None)
    good = next((s for p, s in _LISTING_GOOD if re.search(p, text, re.IGNORECASE)), None)
    if bad and good and re.search(r"(?i)\brev(?:ision)?\b", text):
        return good
    return bad or good


def _is_row(line: str) -> bool:
    """A listing row or a table row, which states no sentence."""
    return "|" in line or _ROW.match(line) is not None


def _name_number(rel: str) -> str | None:
    stem = posixpath.splitext(posixpath.basename(rel))[0]
    for token in re.split(r"[_\s]+", stem):
        if _NUMBER.fullmatch(token) and any(c.isdigit() for c in token):
            return token
    return None


_ISSUERS = [
    "ACI",
    "AISC",
    "AISI",
    "ANSI",
    "ASCE",
    "ASHRAE",
    "ASME",
    "ASTM",
    "AWS",
    "FEMA",
    "IBC",
    "IEC",
    "IEEE",
    "IMC",
    "IPC",
    "ISO",
    "NEC",
    "NEMA",
    "NESC",
    "NETA",
    "NFPA",
    "SMACNA",
    "TIA",
    "UFC",
    "UFGS",
    "UL",
]
_STANDARD_NAME = re.compile(rf"^(?:{'|'.join(_ISSUERS)})\b")
_LIBRARY_FOLDERS = frozenset(
    {"library", "libraries", "code", "codes", "standard", "standards", "reference", "references"}
)


def _kind(rel: str, fmt: str, title: str, head: str, sheet_line: bool) -> str:
    name = posixpath.basename(rel).replace("_", " ")
    if fmt == "dxf":
        return "drawing"
    if fmt == "ifc":
        return "model"
    folders = {f.lower() for f in posixpath.dirname(rel).split("/")}
    if folders & _LIBRARY_FOLDERS or _STANDARD_NAME.match(name):  # a published code, whatever its change number
        return "standard"
    if _CHANGE_NAME.search(posixpath.basename(rel)) or _CHANGE_TEXT.search(title):
        return "change"
    if re.search(r"^\s*SECTION\s+\d{2}\s?\d{2}\s?\d{2}\b", head, re.MULTILINE) or re.search(
        r"PART 1\s*[-\u2013]\s*GENERAL", head
    ):
        return "specification"
    named = f"{name}\n{title}"
    if re.search(r"design criteria|basis of design|design basis|\bcriteria\b", named, re.IGNORECASE):
        return "criteria"
    if re.search(r"calculation|\bcalcs?\b", named, re.IGNORECASE):
        return "calculation"
    if sheet_line and fmt == "pdf":
        return "drawing"
    if re.search(r"^from:\s", head, re.IGNORECASE | re.MULTILINE) and re.search(
        r"^(?:to|subject):\s", head, re.IGNORECASE | re.MULTILINE
    ):
        return "correspondence"
    if re.search(r"\b(?:letter|memorandum|memo)\b", named, re.IGNORECASE):
        return "correspondence"
    if fmt in ("xlsx", "xlsm", "csv", "tsv"):
        return "schedule"
    if re.search(r"\b(?:report|study|survey|assessment|investigation)\b", named, re.IGNORECASE):
        return "report"
    if re.search(r"\bspec(?:ification)?s?\b", named, re.IGNORECASE):
        return "specification"
    if re.search(r"\b(?:UFC|ASCE|NFPA|IBC|ASHRAE|IEEE)\b|\bstandard\b", named):
        return "standard"
    return "other"


def _statements(digest: dict) -> tuple[Statement, ...]:
    found: dict[str, list[Statement]] = {"supersedes": [], "precedence": []}
    for part in digest.get("parts") or []:
        text = str(part.get("text", ""))
        low = text.lower()
        if not any(
            w in low
            for w in (
                "supersed",
                "cancels",
                "voids",
                "withdraws",
                "precedence",
                "conflict",
                "discrepanc",
                "inconsistenc",
                "shall govern",
                "shall prevail",
            )
        ):
            continue
        joined = " ".join(y for y in (_clean(x) for x in text.splitlines()) if not _is_row(y))
        for sentence in _SENTENCES.split(joined):
            for kind, pattern in (("supersedes", SUPERSEDES), ("precedence", _PRECEDENCE)):
                m = pattern.search(sentence)
                if m and len(found[kind]) < MAX_STATEMENTS:
                    found[kind].append(Statement(kind, str(part.get("id", "")), _window(sentence, m.start())))
                    break
        if all(len(v) >= MAX_STATEMENTS for v in found.values()):
            break
    return tuple(found["supersedes"] + found["precedence"])


def _window(sentence: str, at: int) -> str:
    sentence = sentence.strip()
    if len(sentence) <= MAX_STATEMENT_CHARS:
        return sentence
    start = max(0, at - MAX_STATEMENT_CHARS // 2)
    return sentence[start : start + MAX_STATEMENT_CHARS].strip()


def _listings(digest: dict) -> tuple[list[Listing], set[str]]:
    """Rows of a transmittal or register, from its tables and from its text lines; also the lines they came from."""
    found, used = [], set()
    for table in digest.get("tables") or []:
        found += _table_listings(table)
    lines = 0
    for part in digest.get("parts") or []:
        for raw in str(part.get("text", "")).splitlines():
            lines += 1
            if lines > MAX_LISTING_LINES:
                break
            line = _clean(raw)
            m = _ROW.match(line)
            if m:
                used.add(line)
                found.append(
                    Listing(
                        m.group("num"),
                        revision_key(m.group("rev")),
                        m.group("date"),
                        _listing_status(m.group("status")),
                        str(part.get("id", "")),
                        line[:200],
                    )
                )
    unique = list({(x.number, x.revision, x.status): x for x in found}.values())
    return unique, used


def _table_listings(table: dict) -> list[Listing]:
    rows = table.get("rows") or []
    if len(rows) < 2:
        return []
    header = [str(c or "").strip() for c in rows[0]]
    cols: dict[str, int] = {}

    def numbered(i: int) -> int:  # cells shaped like document numbers ("1", "2" item numbers are not)
        return sum(1 for row in rows[1:] if i < len(row) and _NUMBER.search(str(row[i] or "")))

    candidates = [i for i, name in enumerate(header) if _HEADERS["number"].match(name)]
    if candidates and numbered(best := max(candidates, key=numbered)):
        cols["number"] = best
    for key, pattern in _HEADERS.items():
        for i, name in enumerate(header):
            if key != "number" and pattern.search(name) and i not in cols.values():
                cols.setdefault(key, i)
    if "number" not in cols or not ({"revision", "status"} & cols.keys()):
        return []
    out = []
    for row in rows[1:]:
        cells = [str(c or "").strip() for c in row]

        def cell(key: str, cells=cells) -> str:
            i = cols.get(key)
            return cells[i] if i is not None and i < len(cells) else ""

        m = _NUMBER.search(cell("number"))
        if not m:
            continue
        date = _DATE.search(cell("date"))
        out.append(
            Listing(
                m.group(0),
                revision_key(re.sub(r"(?i)^rev(?:ision)?\.?\s*", "", cell("revision"))),
                _iso(date) if date else "",
                _listing_status(cell("status")),
                str(table.get("part", "")),
                " | ".join(cells)[:200],
            )
        )
    return out


def facts(rel: str, digest: dict) -> Facts:
    """What the digest of the file at `rel` says about the document."""
    fmt = str(digest.get("format", ""))
    pid, lines = _head(digest)
    head = "\n".join(lines[:40])
    sheet_lines = [x for x in lines if _SHEET.search(x)]
    title_head = "\n".join(lines[:6])
    kind = _kind(rel, fmt, title_head, head, bool(sheet_lines))
    listings, used = _listings(digest) if kind == "change" else ([], set())
    title = [x for x in _title_lines(lines) if x not in used]
    # Title-block lines first, then the head joined (a date can wrap), then the rest of the title lines.
    sheet_first = [x for x in title if _SHEET.search(x)]
    joined = " ".join(x for x in lines[:6] if x not in used)
    kept = [_keep_segments(x) for x in [*sheet_first, joined, *title] if x]
    evidence: dict[str, str] = {}

    number = None
    name_number = _name_number(rel)
    for line in title:
        if m := _SHEET.search(line):
            number, evidence["number"] = m.group("s"), f"{pid} title line"
            break
    if number is None and name_number:
        number = name_number
        evidence["number"] = f"{pid} title line" if any(name_number in x for x in title) else "file name"
    # A first line's number counts only when the name carries it too: a project number heads every document.
    first = _NUMBER.match(title[0]) if number is None and title else None
    if (
        first
        and any(c.isdigit() for c in first.group(0))
        and ref_key(first.group(0)) in ref_key(posixpath.basename(rel))
    ):
        number, evidence["number"] = first.group(0), f"{pid} title line"

    revision = None
    for line in kept:
        if (found := _revision_in(line)) is not None:
            revision, evidence["revision"] = found, f"{pid} title line"
            break
    date = ""
    for line in kept:
        if (m := _DATE.search(line)) and (date := _iso(m)):
            evidence["date"] = f"{pid} title line"
            break
    status = _status_of(title, revision)
    if status:
        evidence["status"] = f"{pid} title block or stamp"

    sheets = []
    for part in digest.get("parts") or []:
        part_lines = [y for y in (_clean(x) for x in str(part.get("text", "")).splitlines()) if y]
        for line in _title_lines(part_lines):
            if m := _SHEET.search(line):
                sheets.append(m.group("s"))
                break
    if not sheets and kind == "drawing" and number:
        sheets = [number]
    pages = None
    if m := _PAGES.search(head):
        pages = int(m.group("n"))
    return Facts(
        number=number,
        revision=revision,
        date=date,
        status=status,
        kind=kind,
        statements=_statements(digest),
        listings=tuple(listings),
        sheets=tuple(dict.fromkeys(sheets)),
        pages_stated=pages,
        evidence=evidence,
    )


def scale_ratio(note: str) -> float | None:
    """The ratio a drawing scale note states (`1/4" = 1'-0"` is 48, `1:100` is 100); None for none or NTS."""
    text = re.sub(r"^p\d+:\s*", "", note.strip())
    text = text.replace("\u2019", "'").replace("\u2032", "'").replace("\u201d", '"').replace("\u201c", '"')
    text = text.replace("\u2033", '"').replace("''", '"')
    if m := _SCALE_ARCH.search(text):
        num = m.group("num").split()
        value = 0.0
        for piece in num:
            if "/" in piece:
                a, b = piece.split("/")
                value += int(a) / int(b) if int(b) else 0
            else:
                value += float(piece)
        if value <= 0:
            return None
        inches = int(m.group("ft")) * 12 + int(m.group("inch") or 0)
        ratio = inches / value
        return int(ratio) if ratio == int(ratio) else round(ratio, 3)
    if m := _SCALE_RATIO.search(text):
        a, b = int(m.group("a")), int(m.group("b"))
        if a > 0 and b > 0:
            ratio = b / a
            return int(ratio) if ratio == int(ratio) else round(ratio, 3)
    return None


# The drawing graph: what each part of a document defines, calls out, lists and mentions.
REF_LIMIT = 20_000  # mention and table-row refs kept per file; definitions, callouts and listings have their own
_CAPPED = frozenset(["mentions", "row"])
MAX_CONTEXT = 120
SHEET_ID = r"[A-Z]{1,3}-?\d{1,3}(?:\.\d{1,2})?[A-Z]?"
_CALLOUT = re.compile(rf"(?<![\w/.-])(?P<det>\d{{1,3}}|[A-Z]\d?)\s*/\s*(?P<s>{SHEET_ID})(?![\w-])")
_SEE = re.compile(rf"(?i:\b(?:see|refer to)\s+(?:sheet|dwg\.?|drawing)\s+)(?P<s>{SHEET_ID})(?![\w-])")
_DETAIL_ON = re.compile(
    rf"(?i:\b(?:detail|section|elevation)\s+)(?P<det>\w{{1,3}})\s*(?:/|(?i:\bon\b))\s*(?P<s>{SHEET_ID})(?![\w-])"
)
_SPEC_SECTION = re.compile(r"(?<![\d.-])[0-4]\d \d{2} \d{2}(?![\d-]|\.\d)")  # divisions 00 to 49
_GRID_MARK = r"[A-Z]{1,2}(?:\.\d)?(?![\w])|\d{1,3}(?:\.\d)?(?!\w|\.\d)"
_GRID = re.compile(
    rf"(?i:\bgrid(?:\s*line)?s?)\s+(?P<g>{_GRID_MARK})(?:\s*(?:[-/&,]|(?i:and))\s*(?P<g2>{_GRID_MARK}))?"
)
_GRID_WORDS = frozenset(
    ["AN", "AS", "AT", "BE", "BY", "DO", "IF", "IN", "IS", "IT", "NO", "OF", "ON", "OR", "SO", "TO", "UP", "WE"]
)
_INDEX_HEAD = re.compile(r"(?i)\b(?:drawing|sheet) (?:index|list)\b|\blist of drawings\b")
_INDEX_ROW = re.compile(rf"^(?P<s>{SHEET_ID})\s+[A-Z][A-Za-z]")
MAX_INDEX_ROWS = 300


@dataclass(frozen=True)
class Ref:
    ident: str
    part: str
    role: str  # "defines", "callout", "listed", "row" (a table row holds it) or "mentions"
    count: int
    context: str


def ref_key(ident: str) -> str:
    """The form identifiers are matched in: upper case, without spaces, hyphens or dots."""
    return re.sub(r"[\s.\-]", "", ident).upper()


def name_number(rel: str) -> str | None:
    """The document number a file name starts with, if any."""
    return _name_number(rel)


def refs(digest: dict, limit: int | None = None, number: str | None = None) -> list[Ref]:
    """Sheets each part defines (its `SHEET` title line, or the document's own `number`), detail callouts (`3/S-501`,
    "see sheet M-401"), rows of a drawing index, table rows that hold an identifier, and tag-shaped identifiers,
    spec sections and grid lines it mentions; one row per identifier, part (or table row) and role, with a count
    and the first context. Mentions and table rows stop at `limit` (REF_LIMIT), definitions, callouts and
    listings at their own `limit`; what was dropped is one "cut" ref naming the part it began at."""
    limit = REF_LIMIT if limit is None else limit
    rows: dict[tuple[str, str, str], list] = {}
    kept = {True: 0, False: 0}  # by whether the role is capped with the mentions
    dropped: set[tuple[str, str, str]] = set()
    cut: dict[str, str] = {}

    def add(ident: str, part: str, role: str, context: str) -> bool:
        key = (ident, part, role)
        if key in rows:
            rows[key][0] += 1
            return True
        capped = role in _CAPPED
        if kept[capped] >= limit:
            dropped.add(key)
            cut.setdefault("part", part)
            if not capped:
                cut["definitions"] = "yes"
            return False
        kept[capped] += 1
        rows[key] = [1, context[:MAX_CONTEXT]]
        return True

    for part in digest.get("parts") or []:
        pid = str(part.get("id", ""))
        raw_lines = [x.strip() for x in str(part.get("text", "")).splitlines() if x.strip()]
        cleaned = [_clean(x) for x in raw_lines]
        defining = next((i for i in _title_indexes(cleaned) if _SHEET.search(cleaned[i])), None)
        index_rows: set[int] = set()
        for i, line in enumerate(cleaned):
            if _INDEX_HEAD.search(line):
                for j in range(i + 1, min(len(cleaned), i + 1 + MAX_INDEX_ROWS)):
                    if _INDEX_ROW.match(cleaned[j]):
                        index_rows.add(j)
        for i, (raw, line) in enumerate(zip(raw_lines, cleaned, strict=True)):
            taken: list[tuple[int, int]] = []
            if i == defining and (m := _SHEET.search(line)):
                add(m.group("s"), pid, "defines", raw)
                taken.append(m.span("s"))
            if i in index_rows and (m := _INDEX_ROW.match(line)):
                add(m.group("s"), pid, "listed", raw)
                taken.append(m.span("s"))
            for pattern in (_CALLOUT, _DETAIL_ON, _SEE):
                for m in pattern.finditer(line):
                    if any(a <= m.start("s") < b for a, b in taken):
                        continue
                    add(m.group("s"), pid, "callout", m.group(0).strip())
                    taken.append(m.span("s"))
            for m in _NUMBER.finditer(line):
                tag = any(c.isdigit() for c in m.group(0)) and not any(a < m.end() and m.start() < b for a, b in taken)
                if tag:
                    add(m.group(0), pid, "mentions", raw)
            for m in _SPEC_SECTION.finditer(line):
                add(m.group(0), pid, "mentions", raw)
            for m in _GRID.finditer(line):
                for g in (m.group("g"), m.group("g2")):
                    if g and g.upper() not in _GRID_WORDS:
                        add(f"grid {g.upper()}", pid, "mentions", raw)
    if number and re.fullmatch(NUMBER, number) and not any(r == "defines" and i == number for i, _, r in rows):
        parts = digest.get("parts") or []
        hit = next((p for p in parts if number.upper() in str(p.get("text", "")).upper()), parts[0] if parts else None)
        if hit is not None:
            text = str(hit.get("text", ""))
            line = next((x.strip() for x in text.splitlines() if number.upper() in x.upper()), "its document number")
            add(number, str(hit.get("id", "")), "defines", line)
    for table in digest.get("tables") or []:
        tid = str(table.get("id", ""))
        for i, row in enumerate(table.get("rows") or [], start=1):
            cells = ["" if c is None else str(c) for c in row]
            held = dict.fromkeys(
                m.group(0) for c in cells for m in _NUMBER.finditer(c) if any(ch.isdigit() for ch in m.group(0))
            )
            for ident in held:
                add(ident, f"{tid} row {i}", "row", " | ".join(cells))
    found = _as_refs(rows)
    if dropped:
        what = "definitions and mentions" if cut.get("definitions") else "mentions"
        context = f"{what} cut at {limit} per file; {len(dropped)} more from {cut['part']} on were not indexed"
        found.append(Ref("", cut["part"], "cut", len(dropped), context))
    return found


def _title_indexes(lines: list[str]) -> list[int]:
    n = len(lines)
    picked = list(range(min(6, n))) + list(range(max(0, n - 20), n))
    return list(dict.fromkeys(picked + [i for i, x in enumerate(lines) if _SHEET.search(x)]))


def _as_refs(rows: dict[tuple[str, str, str], list]) -> list[Ref]:
    return [Ref(ident, part, role, n, context) for (ident, part, role), (n, context) in rows.items()]
