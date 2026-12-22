"""The deliverable manifest: the graded paths a task instruction asks for, found by fixed patterns.

A path is a deliverable when an output verb comes before it in the same sentence (a list of paths joined by
commas or "and" shares one verb, and a parenthetical aside is out of its reach), or when it sits in an output
folder such as `output/`. A negated verb ("do not write to") reaches nothing, and paths offered as a choice
("`a.docx` or `a.pdf`") are left out, since either may be the one produced. Template and schema files are
inputs, never deliverables, and neither is the working folder itself. A file name written with a placeholder the
instruction declares ("for each site S in {NORTH, SOUTH}: `PLAN_S.dxf`") stands for one file per value.
"""

import dataclasses
import posixpath
import re
from dataclasses import dataclass, field
from pathlib import PurePosixPath

from ple.roundtrip import format_of
from ple.switches import enabled

OUTPUT_FOLDERS = {"output", "outputs", "submission", "deliverables"}
INPUT_FOLDERS = {"template", "templates"}
# Past forms such as "delivered" or "produced" usually describe inputs, so only forms that ask for output count.
VERBS = re.compile(
    r"\b(?:writes?|written|writing|save[sd]?|saving|name|named|deliver|delivers|hand(?:s|ed)? back|returns?"
    r"|produces?|submit(?:s|ted)?|package[sd]?|zip(?:s|ped)?|puts?|place[sd]?)\b",
    re.IGNORECASE,
)
DELIVERABLES_HEADING = re.compile(
    r"^(#{1,4})\s*(?:Deliverables?|What (?:to|you must) deliver|What you are asked to produce|Expected output"
    r"|Deliverable (?:format|schema)|Packaging)\b",
    re.IGNORECASE,
)
_SENTENCES = re.compile(r"(?<=[.!?])\s+|\n+")
_BACKTICKS = re.compile(r"`([^`\n]+)`")
_WORDS = re.compile(r"[^\s`'\"()<>\[\]{},;]+")
_JOINERS = re.compile(r"^(?:[\s,;&]|\band\b|\bor\b)*$", re.IGNORECASE)
_MEMBER_LINE = re.compile(r"^(?:\s?(?:[-*+]|\d+[.)])\s+|\s*\||#{2,6}\s+|\*\*\d+[.)]\s+)(.*)$")
_MEMBER_NAME = re.compile(r"^(?:\d+[.)]\s*)?[*_`\s]*([^\s`*|:,;()]+)")
_FILE_NAME = re.compile(r"^\w[\w.-]*\.[A-Za-z0-9]{1,8}$")
_HEADING = re.compile(r"^(#{1,6})\s")
_OR = re.compile(r"\bor\b", re.IGNORECASE)
# "Do not write", "never save", "don't put": a negation just before the verb, with at most one word between.
_NEGATION = re.compile(r"(?:\bnot|\bnever|n't)\s+(?:\w+\s+)?$", re.IGNORECASE)
# A folder offered for temporary work is not the one deliverables are counted from.
_SCRATCH = re.compile(r"\b(?:tmp|temp\w*|scratch|intermediate|cache)\b", re.IGNORECASE)
# "You are working in `/x`", "Your working directory is `/x`": the folder the instruction's relative paths start from.
_STATED_WORKDIR = re.compile(
    r"\bwork(?:ing)?\s+(?:in|from|directory|folder|dir)\b[^`\n]{0,40}`(/[^`\s]+)`", re.IGNORECASE
)
# "P in {CUP, ANNEX}", "S ∈ {`EAST`, `WEST`}": a placeholder and the names it stands for. Only one letter or two
# capitals count: a longer word before a set ("status in {OPEN, CLOSED}") is a column with its allowed values.
_PLACEHOLDER = re.compile(r"\b([A-Za-z]|[A-Z]{2})\s+(?:in|∈)\s+\{([^{}\n]{1,200})\}")
_PLACEHOLDER_VALUE = re.compile(r"^[A-Za-z0-9][\w-]{0,30}$")
_NAME_PARTS = re.compile(r"([_.-])")
MAX_PLACEHOLDER_VALUES = 12


@dataclass(frozen=True)
class Deliverable:
    path: str
    format: str | None
    kind: str  # "file" or "dir"
    members: tuple[str, ...] = ()


@dataclass
class Manifest:
    workdir: str
    deliverables: list[Deliverable] = field(default_factory=list)
    optional: list[Deliverable] = field(default_factory=list)  # paths the instruction allows but does not require

    def _norm(self, path: str) -> str:
        return posixpath.normpath(posixpath.join(self.workdir, path))

    def get(self, path: str) -> Deliverable | None:
        """The deliverable at `path`; a file inside a directory deliverable counts as a file deliverable."""
        target = self._norm(path)
        for d in self.deliverables:
            if d.path == target:
                return d
        for d in self.deliverables:
            if d.kind == "dir" and target.startswith(d.path.rstrip("/") + "/"):
                return Deliverable(target, format_of(target), "file")
        return None

    def covers(self, path: str) -> bool:
        return self.get(path) is not None

    def in_output_folder(self, d: Deliverable) -> bool:
        return _in_output_folder(d.path, self.workdir, d.kind == "dir")

    def folders(self) -> list[str]:
        """Folders that hold deliverables: parents of file deliverables plus the directory deliverables."""
        found = {posixpath.dirname(d.path) if d.kind == "file" else d.path for d in self.deliverables}
        return sorted(found)

    def to_dict(self) -> dict:
        return {
            "workdir": self.workdir,
            "deliverables": [{**dataclasses.asdict(d), "members": list(d.members)} for d in self.deliverables],
        }


@dataclass(frozen=True)
class _Token:
    start: int
    end: int
    text: str


def _path_tokens(sentence: str) -> list[_Token]:
    tokens = []
    for m in _BACKTICKS.finditer(sentence):
        text = m.group(1).strip()
        if "://" in text or (re.search(r"\s", text) and not text.startswith("/")):
            continue
        if "/" in text or format_of(text):
            tokens.append(_Token(m.start(), m.end(), text))
    masked = _BACKTICKS.sub(lambda m: " " * len(m.group(0)), sentence)
    for m in _WORDS.finditer(masked):
        text = m.group(0).rstrip(".:!?")
        if not text or "://" in text:
            continue
        if text.endswith("/") or format_of(text):
            tokens.append(_Token(m.start(), m.start() + len(text), text))
    return sorted(tokens, key=lambda t: t.start)


def _after_verb(sentence: str, tokens: list[_Token], index: int) -> bool:
    """Whether an output verb reaches tokens[index]: it comes before it with only joined paths in between,
    and the token is not inside a parenthesis opened after the verb."""
    i = index
    while True:
        gap_start = tokens[i - 1].end if i > 0 else 0
        verbs = list(VERBS.finditer(sentence, gap_start, tokens[i].start))
        if verbs:
            verb = verbs[-1]
            if _NEGATION.search(sentence[max(0, verb.start() - 30) : verb.start()]):
                return False
            reach = sentence[verb.end() : tokens[index].start]
            return reach.count("(") <= reach.count(")")
        if i == 0 or not _JOINERS.match(sentence[gap_start : tokens[i].start]):
            return False
        i -= 1


def _alternatives(sentence: str, tokens: list[_Token]) -> set[int]:
    """Indices of the tokens in each run of joined paths that offers a choice ("`a.docx` or `a.pdf`")."""
    found: set[int] = set()
    run, choice = [0], False
    for i in range(1, len(tokens) + 1):
        gap = sentence[tokens[i - 1].end : tokens[i].start] if i < len(tokens) else None
        if gap is not None and _JOINERS.match(gap):
            run.append(i)
            choice = choice or bool(_OR.search(gap))
            continue
        if choice:
            found.update(run)
        run, choice = [i], False
    return found


def _stated_workdir(instruction: str) -> str | None:
    """The folder the instruction says it works in, unless it is offered only for temporary files."""
    for m in _STATED_WORKDIR.finditer(instruction):
        rest = re.split(r"[.!?\n]", instruction[m.end() : m.end() + 80], maxsplit=1)[0]
        if not _SCRATCH.search(m.group(1) + " " + rest):
            return posixpath.normpath(m.group(1))
    return None


def _holds_workdir(d: Deliverable, workdir: str) -> bool:
    return d.kind == "dir" and (workdir.rstrip("/") + "/").startswith(d.path.rstrip("/") + "/")


def _segments(path: str, workdir: str, is_dir: bool) -> list[str]:
    """The folder names of `path`, counted from inside `workdir` when it lies there."""
    rel = posixpath.relpath(path, workdir) if path.startswith(workdir.rstrip("/") + "/") else path
    parts = PurePosixPath(rel).parts
    return [s.lower() for s in (parts if is_dir else parts[:-1])]


def _in_output_folder(path: str, workdir: str, is_dir: bool) -> bool:
    return any(s in OUTPUT_FOLDERS for s in _segments(path, workdir, is_dir))


def _is_input(d: Deliverable, token: str, workdir: str) -> bool:
    if d.path.endswith(".schema.json") or any(s in INPUT_FOLDERS for s in _segments(d.path, workdir, True)):
        return True
    # A relative token with no extension and no trailing slash ("12/k") is a value, unless it names an output folder.
    loose_dir = d.kind == "dir" and not token.endswith("/") and not token.startswith("/")
    return loose_dir and not _in_output_folder(d.path, workdir, True)


def _deliverable(token: str, workdir: str) -> Deliverable:
    is_dir = token.endswith("/") or PurePosixPath(token).suffix == ""
    path = posixpath.normpath(posixpath.join(workdir, token.rstrip("/") or "/"))
    if is_dir:
        return Deliverable(path, None, "dir")
    return Deliverable(path, format_of(path), "file")


def _placeholders(instruction: str) -> dict[str, tuple[str, ...]]:
    """The placeholders an instruction declares with the names each stands for. A set that is not a short list
    of plain names (a range, a formula) declares none."""
    found: dict[str, tuple[str, ...]] = {}
    for m in _PLACEHOLDER.finditer(instruction):
        values = tuple(v.strip(" `'\"*") for v in m.group(2).split(","))
        if 2 <= len(values) <= MAX_PLACEHOLDER_VALUES and all(_PLACEHOLDER_VALUE.match(v) for v in values):
            found.setdefault(m.group(1), values)
    return found


def _expand(name: str, placeholders: dict[str, tuple[str, ...]]) -> list[str]:
    """The file names `name` stands for: a part of it that is a declared placeholder takes each of its values.
    Parts are what underscores, hyphens and dots separate, so a placeholder letter inside a word is left alone."""
    names = [name]
    for placeholder, values in placeholders.items():
        expanded = []
        for n in names:
            parts = _NAME_PARTS.split(n)
            if placeholder not in parts[:-1]:  # the last part is the extension
                expanded.append(n)
                continue
            expanded += ["".join(v if part == placeholder else part for part in parts) for v in values]
        names = expanded
    return names


def _section_members(instruction: str, zip_name: str) -> tuple[str, ...]:
    """File names listed for the zip: items under a deliverables heading, or after a line naming the zip and
    what it contains, up to the next heading of the same or higher level."""
    members: list[str] = []
    level = None  # the heading level that ends the current member region; 7 ends at any heading
    listed = False  # a region opened by a "contains" line ends with its list
    for line in instruction.splitlines():
        heading = _HEADING.match(line)
        item = _MEMBER_LINE.match(line)
        if heading and level is not None and len(heading.group(1)) <= level:
            level = None
        if level == 7 and listed and not item and not (line[:1].isspace() and line.strip()):
            level = None  # a blank or unindented line ends the list; an indented one continues an item
        if heading and (found := DELIVERABLES_HEADING.match(line)):
            level, listed = len(found.group(1)), False
            continue
        if level is None:
            if zip_name in line and re.search(r"\bcontain", line, re.IGNORECASE):
                level, listed = 7, False
            continue
        listed = listed or item is not None
        name = _MEMBER_NAME.match(item.group(1)) if item else None
        if not name:
            continue
        text = name.group(1).rstrip(".")
        if _FILE_NAME.match(text) and text != zip_name and text not in members:
            members.append(text)
    return tuple(members)


def _each_file(d: Deliverable, placeholders: dict[str, tuple[str, ...]]) -> list[Deliverable]:
    """The file deliverables `d` stands for when its name is written with a declared placeholder."""
    if d.kind != "file":
        return [d]
    folder = posixpath.dirname(d.path)
    names = _expand(posixpath.basename(d.path), placeholders)
    return [dataclasses.replace(d, path=posixpath.join(folder, n)) for n in names]


# A permission that governs the path's own clause: "you may write", "(optional)", "is optional". "Optional" as a
# plain adjective ("the optional survey data") describes an input, not the deliverable.
_OPTIONAL = re.compile(
    r"(?i)\boptionally\b|\(optional|\boptional\s*[:)]|^\W*optional\b|\b(?:is|are)\s+optional\b|"
    r"\byou may(?!\s+(?:need|have|not|be\s+required|also\s+need))\b|\bif you (?:wish|like|want)\b|\bat your option\b"
)
# A clause ends at a comma, semicolon or dash, at "but", and at a word that makes the rest required.
_CLAUSE_BREAK = re.compile(r"(?i)[,;\u2014\u2013]|\s-\s|\bbut\b|\b(?:must|shall|required|need to)\b")
# A leading phrase that grants the clause after it: "If you wish, add ..."
_OPTION_LEAD = re.compile(r"(?i)^\W*(?:optionally|if you (?:wish|like|want)|at your option)\W*$")


def _optional_before(sentence: str, start: int) -> bool:
    """Whether a permission governs the clause that leads up to the path at `start`."""
    parts = _CLAUSE_BREAK.split(sentence[:start])
    if _OPTIONAL.search(parts[-1]):
        return True
    return len(parts) >= 2 and _OPTION_LEAD.match(parts[-2]) is not None


def extract(instruction: str, workdir: str) -> Manifest:
    """Finds the deliverables an instruction asks for. Relative paths are resolved against the folder the
    instruction says it works in, or else `workdir`."""
    workdir = _stated_workdir(instruction) or workdir
    found: dict[str, tuple[Deliverable, str]] = {}
    optional: set[str] = set()
    for sentence in _SENTENCES.split(instruction):
        tokens = _path_tokens(sentence)
        choices = _alternatives(sentence, tokens)
        for i, token in enumerate(tokens):
            d = _deliverable(token.text, workdir)
            if i in choices or d.path in found or _is_input(d, token.text, workdir) or _holds_workdir(d, workdir):
                continue
            if _after_verb(sentence, tokens, i) or _in_output_folder(d.path, workdir, d.kind == "dir"):
                found[d.path] = (d, token.text)
                if _optional_before(sentence, token.start):
                    optional.add(d.path)
    # A bare file name ("zip -r submission.zip") refers to the deliverable of that name found with its folder.
    named = {posixpath.basename(d.path) for d, token in found.values() if "/" in token}
    deliverables = [d for d, token in found.values() if "/" in token or posixpath.basename(d.path) not in named]
    placeholders = _placeholders(instruction)
    if placeholders:
        deliverables = [e for d in deliverables for e in _each_file(d, placeholders)]
    zips = [d for d in deliverables if d.format == "zip"]
    if len(zips) == 1:
        siblings = {posixpath.basename(d.path) for d in deliverables if d is not zips[0]}
        listed = _section_members(instruction, posixpath.basename(zips[0].path))
        members = tuple(dict.fromkeys(e for m in listed for e in _expand(m, placeholders) if e not in siblings))
        if members:
            deliverables = [dataclasses.replace(d, members=members) if d is zips[0] else d for d in deliverables]
    if enabled("optional") and optional:
        return Manifest(
            workdir,
            [d for d in deliverables if d.path not in optional],
            [d for d in deliverables if d.path in optional],
        )
    return Manifest(workdir, deliverables)
