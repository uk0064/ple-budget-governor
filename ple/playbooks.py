"""The task's fingerprint, read from what can be seen of it (the instruction, the deliverables it names and the
files it ships), and the playbooks it picks: how to work a design and optimization task, a calculation task, or
a document review or memo. Never a task's name: only what any task of the same kind would show."""

import posixpath
import re
from dataclasses import dataclass

MEMO = (".md", ".docx", ".pdf", ".txt", ".html")
# code a grader runs, and model files a grader loads into a solver
EXECUTABLE = (".py", ".ipynb", ".sh", ".js", ".m", ".r", ".jl", ".inp", ".idf", ".osm")
# asking to minimise, maximise or optimise; limit words ("at least", "the maximum allowed") and the smallest size
# that passes (a sizing calculation) are not objectives
OBJECTIVE = re.compile(
    r"(?i)\b(?:(?:minimi[sz]|maximi[sz]|optimi[sz])(?:e|es|ed|ing|ation)|optimal|optimum|cheapest|least[- ]cost"
    r"|lowest[- ](?:total[- ])?cost|fewest|most economical|objective function)\b"
)
# review items to answer: the verb "review" alone is reading the inputs, and an RFI log or RFI responses are inputs
REVIEW = re.compile(
    r"(?i)\b(?:review(?:er'?s?)? comments?|comments? (?:log|sheet|responses?)"
    r"|(?:answer|respond to|reply to|address)(?: the| each| every| all)?"
    r" (?:review comments?|comments?|rfis?|requests? for information)"
    r"|mark-?ups?|redlines?|dispositions?|non-?conformances?|deficienc(?:y|ies)|discrepanc(?:y|ies)"
    r"|exceptions? taken|revise and resubmit|plan check|peer review|submittal review"
    r"|review (?:the |this |each |every |a )?submittals?)\b"
)
# all-or-nothing gates: a version that fails one fails whole
GATES = re.compile(
    r"(?i)\b(?:clash[- ]free|no clashes|without (?:any )?clashes|zero clashes|pass/fail|all-or-nothing|go/no-go"
    r"|(?:every|all|each) (?:\w+ ){0,3}(?:must|shall|should|needs? to|has to|have to) (?:be )?"
    r"(?:served|connected|reached|supplied)"
    r"|no (?:\w+ ){0,3}(?:may|can|shall|must|should) (?:be )?(?:left )?(?:unserved|unconnected|unreached|unsupplied))\b"
)
DISCIPLINES = {
    "electrical": r"feeders?|panels?|voltage|transformers?|breakers?|circuits?|switchgear|lighting|kva|conduits?",
    "mechanical": r"ducts?|hvac|chillers?|boilers?|airflow|cfm|cooling|heating|ventilation|ahus?",
    "plumbing": r"pip(?:e|es|ing)|plumbing|fixtures?|drains?|sanitary|domestic water|risers?",
    "fire": r"sprinklers?|fire|egress|smoke",
    "structural": r"beams?|columns?|slabs?|footings?|rebar|diaphragms?|shear|moments?|steel|concrete|loads? path",
    "civil": r"grading|stormwater|culverts?|roads?|pavement|sewer|catchments?|runoff",
    "geotechnical": r"soils?|boreholes?|piles?|bearing capacity|settlement|retaining",
    "energy": r"energy|solar|pv|batter(?:y|ies)|insulation|u-value|thermal",
}
_DISCIPLINES = {name: re.compile(rf"(?i)\b(?:{words})\b") for name, words in DISCIPLINES.items()}

LINES: dict[str, dict[str, str]] = {
    "design": {
        "schedule": (
            "Build a checker for the deliverable's constraints, and for its objective if it has one, first; then a"
            " feasible design; then improve it in one chain of changes: keep a change only when the checker shows it"
            " feasible and better, and stop when changes no longer help."
        ),
        "compute": "Run the checker on each version and keep the best feasible one at its path.",
        "check": "Run the checker on the issued design once more and confirm every constraint holds.",
    },
    "calc": {
        "schedule": (
            "Set out each input with its source and unit, calculate step by step, and check each result against"
            " its limit."
        ),
        "compute": "Put each result into the deliverables as soon as it is calculated, with its inputs and units.",
        "check": "Recompute the governing results a second way and confirm each one meets its limit.",
    },
    "review": {
        "schedule": (
            "List every review item to answer, answer each with a disposition and the document, sheet or clause"
            " that supports it, and put the conclusion first."
        ),
        "compute": "Give every item a disposition and cite where it comes from.",
        "check": "Confirm every item has a disposition and every citation points to the right place.",
    },
    "gates": {
        "schedule": (
            "Find the all-or-nothing gates first, such as clash-free routes or every load served; a version that"
            " fails one fails whole."
        ),
        "compute": "Check every all-or-nothing gate on each version before improving anything else.",
        "check": "Confirm every all-or-nothing gate holds on the issued version.",
    },
    "memo": {
        "schedule": (
            "In the memo, state the basis of design (the governing requirements and the inputs, with their"
            " sources), cite the calculation behind each number it gives, and put the conclusion first."
        ),
        "compute": "Write each number into the memo as soon as it is calculated, with its inputs and source.",
        "check": (
            "Read the memo as its reviewer would: every number traced to a calculation or a source, and every"
            " requirement answered."
        ),
    },
}


@dataclass(frozen=True)
class Fingerprint:
    formats: tuple[str, ...]  # the deliverables' extensions
    executable: bool  # a deliverable is code or a model file that a grader runs
    memo: bool  # a deliverable is a document a grader reads
    objective: bool  # the instruction asks to minimise, maximise or optimise something
    review: bool  # the instruction names review items to answer: comments, RFIs, mark-ups, dispositions
    inputs: tuple[str, ...]  # the extensions of the files the task ships
    disciplines: tuple[str, ...]  # the disciplines the instruction's words point to
    gates: bool = False  # the instruction names an all-or-nothing gate: clash-free, every load served


def _extensions(paths) -> tuple[str, ...]:
    return tuple(sorted({ext for p in paths if (ext := posixpath.splitext(str(p))[1].lower())}))


def fingerprint(instruction: str, deliverables: list[str], inputs: list[str]) -> Fingerprint:
    formats = _extensions(deliverables)
    text = instruction or ""
    return Fingerprint(
        formats,
        any(f in EXECUTABLE for f in formats),
        any(f in MEMO for f in formats),
        OBJECTIVE.search(text) is not None,
        REVIEW.search(text) is not None,
        _extensions(inputs),
        tuple(name for name, words in _DISCIPLINES.items() if words.search(text)),
        GATES.search(text) is not None,
    )


def choose(fp: Fingerprint) -> list[str]:
    """The playbooks for the task, in the order to run them: design for an objective or an executable output,
    review for a memo that answers review items, memo for another memo, calc otherwise; an executable output with a memo runs design
    and then the memo's half: review when the instruction names review items, memo otherwise. A task with
    all-or-nothing gates adds the gate lines last."""
    return _chosen(fp) + (["gates"] if fp.gates else [])


def _chosen(fp: Fingerprint) -> list[str]:
    if fp.executable and fp.memo:
        return ["design", "review" if fp.review else "memo"]
    if fp.objective or fp.executable:
        return ["design"]
    if fp.memo and fp.review:
        return ["review"]
    if fp.memo:
        return ["memo"]
    return ["calc"]


def lines(names: list[str], part: str) -> str:
    """The playbooks' sentences for one part (schedule, compute or check), in order, joined by spaces."""
    return " ".join(LINES[name][part] for name in names if name in LINES)
