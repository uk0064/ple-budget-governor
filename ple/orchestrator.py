"""Moves a task through its states as its budget is used.

The model gets the schedule in its first message. Before each model call this looks at the share of the budget
used, the larger of the spend share and the time share, and hands back a brief when the next state is due, when
a first version of the deliverables is late, or when the deliverables have stopped changing. The loop appends
the brief to the conversation; nothing here calls the model. Every entry point is safe to call from the loop:
a failure is logged and reads as "nothing to say".
"""

import asyncio
import contextlib
import copy
import functools
import json
import os
import posixpath
import re
import sys
import weakref
from collections import Counter
from dataclasses import dataclass, field
from typing import Any

import taskbridge
from ple import (
    actions,
    asks,
    closing,
    domain,
    governor,
    guard,
    independent,
    keepreads,
    playbooks,
    profiles,
    reextract,
    trace,
)
from ple.budget import WRAP_UP_SHARE
from ple.governor import Governor
from ple.safekeep import Put
from ple.switches import enabled

SCHEDULE = """

How this task is run
You have {budget}. The work moves through stages, and you will be told when each one ends:
1. Read: the task and the documents that govern it (to about 10% of the budget).
2. Basis: the requirements, the inputs and the method (to about 20%).
3. First version: every deliverable, complete, at its path by about 25%. Provisional values are fine; a missing file scores nothing.
4. Improve: refine the deliverables in place (to about 70%).
5. Check: check what you issued against the requirements (to about 85%).
6. Issue: make sure every deliverable is at its path, then give your final summary."""
BASIS = (
    "Stage 2, basis ({used}% of the budget used). Stop reading for now. Settle the requirements each deliverable"
    " must meet, the inputs you will use and where each comes from, and the method."
)
BASIS_RECORD = " Record each hard requirement with the requirement tool."
BASIS_BACK = (
    "Back to stage 2, basis ({used}% of the budget used). The basis is not settled yet: {gaps}. Record each"
    " hard requirement with its limit, from the cited clause or a published standard (record that as an"
    " assumption), before the first version, which is due at {until}% of the budget."
)
BASIS_RETURN_SHARE = 0.05
DOCS_BACK = (
    "Back to document control ({used}% of the budget used). Which version is current is not settled for: {gaps}."
    " Before the basis, read their title blocks, transmittals or document listings, and record the governing"
    " version of each with decide (which document governs and why); take values only from it. The basis starts"
    " at {until}% of the budget."
)
DOCS_RETURN_SHARE = 0.03
CHECK_BACK = (
    "Back to the check ({used}% of the budget used). These hard requirements have never been checked: {gaps}."
    " Check each against the value the deliverable states, with check, or bind it to where the deliverable"
    " states it so the harness checks it; fix any that fails. QA starts at {until}% of the budget."
)
CHECK_RETURN_SHARE = 0.03
CHECK_BOX_SEC = 20.0
SCOPED = ("kb_search", "kb_read", "kb_table", "kb_refs", "kb_view_page", "kb_count", "delegate")
REFUSED = (
    "error: {name} is closed in the issue stage: the deliverables are being issued now, so no new reading."
    " Finish them with what you have: read_file, write_file and bash still work."
)
ESCALATED = (
    " That is the second note in a row with no change to the deliverables. Until one of them is written or"
    " changes, only write_file, edit_file and commands that write files or run your generator will run."
)
WRITE_ONLY = (
    "Refused: the deliverables have not changed since the note at {since}%, so this turn is for writing them."
    " Write or edit a deliverable, or run the command that builds it; reading opens again once one changes."
)
ESCALATE_FOR = 0.05  # the share of the budget write-only turns last at most
MAX_REFUSED = 6  # the refusals write-only turns end after
WRITE_ONLY_CLOSED = ("read_file", "delegate")  # with every kb_ tool
WRAPPERS = {"sudo", "env", "time", "timeout", "nice", "xargs", "command", "exec", "nohup"}
READERS = {
    "cat", "head", "tail", "less", "more", "grep", "egrep", "fgrep", "rg", "ag", "ls", "find", "wc", "stat", "file",
    "diff", "cmp", "jq", "awk", "gawk", "sed", "sort", "uniq", "cut", "tr", "nl", "column", "xxd", "od", "hexdump",
    "strings", "echo", "printf", "pwd", "du", "df", "tree", "which", "type", "true", "false", "test", "[",
    "basename", "dirname", "realpath", "readlink", "md5sum", "sha1sum", "sha256sum", "cksum", "date", "whoami",
    "id", "uname", "printenv", "cd", "pdfinfo", "identify", "exiftool",
}  # fmt: skip
_FIND_ACTS = ("-exec", "-execdir", "-ok", "-okdir", "-delete", "-fprint", "-fprint0", "-fprintf", "-fls")
_SEGMENTS = re.compile(r"\|\||&&|(?<![>&])&(?![>&])|[|;\n]|\$\(|`")  # not the & of 2>&1 or &>
_REDIRECT = re.compile(r"(?<![0-9&<>])>>?\s*([^\s&>|;]+)")
RANKED = 15
RANK_NOTE = "\n\nApp tools for this stage: {names} (call mcp_find for their parameters)."
STAGE_WORDS = {
    "basis": "requirement standard limit specification criteria rule code read get list property",
    "compute": "calculate compute run solve design size route place create add update generate",
    "check": "check validate verify clash test analyze inspect measure",
    "qa": "check validate verify clash test analyze inspect measure",
    "issue": "export save write publish report sheet drawing print",
}
_RANK_STOP = frozenset(
    ["the", "and", "for", "with", "from", "into", "that", "this", "each", "your", "are", "not", "all", "any", "its"]
)
COMPUTE = (
    "Stage 3, first version ({used}% of the budget used). Write a complete first version of every deliverable"
    " now{paths}. Every required file, sheet, table and section must exist, with provisional values where you are"
    " not sure. Then improve it in place; do not start over."
)
IMPROVE = (
    "Stage 4, improve ({used}% of the budget used). A first version of every deliverable exists."
    " Improve the deliverables in place; do not start over."
)
REMINDER = (
    "{used}% of the budget is used and these deliverables do not exist yet: {missing}."
    " Write them now, complete, with what you have. Nothing else matters until they exist."
)
CHECK = (
    "Stage 5, check ({used}% of the budget used). Stop adding scope. Open each deliverable and check it against"
    " the task's requirements; fix only what is wrong."
)
REVIEW = (
    "Review {memos} as the senior engineer who will grade it: write 6 to 10 criteria that engineer would grade"
    " this task's memo on (conclusion first, the governing basis, the assumptions, the calculations shown, every"
    " requested item answered with a disposition, and the task's own asks), grade the memo against each as meets,"
    " partly or misses, then fix the top three misses once and go on."
)
MEMO_FORMATS = (".md", ".docx", ".pdf", ".txt", ".html")
NOTHING_DELIVERED = (
    "You answered without calling a tool, but these deliverables do not exist yet: {missing}."
    " Write them now, then answer again."
)
QA = "These problems remain in the issued files. Fix only these, then answer again."
ISSUE = (
    "Stage 6, issue ({used}% of the budget used). The budget is almost spent, so start nothing new."
    " Make sure every deliverable is at its path{paths}."
)
ISSUE_MISSING = " Still missing: {missing}. Write the best version you have now."
ISSUE_END = " Then answer without calling a tool: your final summary."
KEEP_CURRENT = (
    "\nKeep the deliverables current: whenever you have a better result, put it into the files."
    " The files are graded as they stand when the budget ends."
)
BUILD_HINT = " If you produce them with a script, keep it re-runnable and outside the deliverable folders."
LIVE_HINT = " Finish one part, put it into the files, then take the next."
STANDSTILL = (
    "{used}% of the budget is used and the deliverables have not changed since {since}%. The files are graded as"
    " they stand when the budget ends. Put your results so far into the deliverables now: re-run your build"
    " script or edit the files in place. Then carry on, and update them again as results come in."
)
PLATEAU = (
    "The objective {name} improved less than 1% over the last 3 passes ({values}); stop refining it, put the best"
    " result in the deliverables and check it."
)
PLATEAU_OPEN = (
    "The objective {name} improved less than 1% over the last 3 passes ({values}); before you stop refining it,"
    " meet the hard requirements still open: {open}."
)
CLOSED = (
    "Every hard requirement passes its check. Stop refining: make sure the final version is at its path, then check it."
)
CHECK_STANDSTILL = (
    " The deliverables have not changed since {since}%: first put the results you have into them, in one step."
)
ISSUE_STANDSTILL = (
    " The files at the paths have not changed since {since}%. If you hold better results, write them into the"
    " files now in one short step; if that step fails, leave the files as they are."
)
NOT_WRITTEN = (
    " These deliverables were not written: {missing}. Say so plainly and give the results you have; do not"
    " describe a file that is not there. Leave out a path the task does not ask for."
)
MAX_SAME_NOTE = 2  # how often the same list of problems is sent: once as found, once as still there
LAST_LOOK_SEC = 5.0  # for the look at the deliverables as the loop ends
SPEND_IS_UP = "This task's spending limit is almost reached."
TIME_IS_UP = "The time for this part of the work is up."
CHECK_SHARE = 0.25  # of the cap and of the time: what the first conversation leaves for the independent check
CHECK_MIN_SHARE = 0.10  # no check with less of the cap left before the point where a trial stops
CHECK_MIN_SEC = 120  # nor with less time than this before the loop's margin for the summary
OPEN_SEC = 120  # for the first conversation's summary and the look at its files, before the check starts
TEXTS_SEC = 60.0  # for reading the deliverables' text before the check
CHECK_WRAP_AT = 0.75  # of the check's own budget, when it is told to finish


@dataclass(frozen=True)
class Window:
    """The part of a trial's budget one conversation may use, from and to: US$ spent, and seconds gone. An end
    that is None is the trial's own."""

    spend_from: float = 0.0
    spend_to: float | None = None
    sec_from: float = 0.0
    sec_to: float | None = None


@dataclass
class Run:
    governor: Governor = field(default_factory=Governor)
    window: Window = field(default_factory=Window)
    to_check: bool = False  # an independent check follows this conversation
    checking: bool = False  # this conversation is the independent check
    summary: str = ""  # in the check: the last whole summary, the first conversation's until the check has its own
    as_of: dict | None = None  # in the check: what the deliverables looked like when `summary` was written
    wrapped: bool = False  # the check has been told to finish
    answered: bool = False  # the check has answered once
    finished: bool = False  # the conversation ended with an answer of its own, not cut short
    began: dict | None = None  # in the check: what the deliverables looked like as it began
    kept: dict[str, str] = field(default_factory=dict)  # in the check: copies of the deliverables as it began
    back: dict[str, Put] = field(default_factory=dict)  # by path: what was put back from them, or could not be
    told: dict[str, Put] = field(default_factory=dict)  # what of that the call for the final summary was told
    compared: bool = False  # since the last model call the deliverables were compared with them, and all are whole
    total_sec: float | None = None  # the trial's time when this began; None without a deadline
    first_version: bool = False  # every deliverable has been seen written
    stopped: str = ""  # what ended the conversation, once `out_of_budget` has: "spend" or "time"
    sent: Counter = field(default_factory=Counter)  # lists of problems sent so far, and how often
    stamps: dict | None = None  # what the deliverables looked like when last read; None when never read
    reviewed: bool = False  # the review of the memos has been asked for
    effort: str | None = None  # the reasoning effort last sent in place of the configured one
    playbooks: list[str] | None = None  # the playbooks the task's fingerprint picked; None until picked
    plateaued: set = field(default_factory=set)  # the objectives that were told to stop
    closed: bool = False  # the model was told that every hard requirement passes
    reextracted: bool = False  # the requirements were read again in a clean pass
    held: tuple[str, float] | None = None  # after a return: the state returned to and the share it ends at
    compacted: set[str] = field(default_factory=set)  # the states whose entry compacted the conversation
    brief: str = ""  # the brief the current state began with
    rebrief: bool = False  # a stage compaction is under way: its brief goes back if the compaction cut it
    halted: str | None = None  # the stage a stage-level run ended after
    used: float = 0.0  # the share of the budget used at the last call
    at: float = 0.0  # the share of the whole trial's budget used at the last look, for the log
    deferred: bool = False  # a compaction waited for the first version
    nudged: int = 0  # reminders and standstill notes sent since the deliverables last changed or turns went write-only
    written: int = 0  # how many deliverables had been written at the last look, before the first version
    write_only: tuple[float, int] | None = None  # while turns are write-only: the share they began at, its percent
    refused: int = 0  # the tool calls refused since turns went write-only
    wrote: set[str] = field(default_factory=set)  # the paths write_file and edit_file were called on


_runs: "weakref.WeakKeyDictionary[Any, Run]" = weakref.WeakKeyDictionary()
_catalogs: "weakref.WeakKeyDictionary[Any, dict[str, str]]" = weakref.WeakKeyDictionary()


def set_catalog(session, catalog: dict[str, str]) -> None:
    """Keeps the app tools offered through `mcp_find`, name to description, for the stage briefs."""
    _catalogs[session] = dict(catalog)


def _words(text: str) -> set[str]:
    text = re.sub(r"\S*/\S*", " ", text.lower())  # paths say nothing about the work
    out = set()
    for w in re.findall(r"[a-z0-9]{3,}", text.replace("_", " ")):
        if w in _RANK_STOP:
            continue
        if w.endswith(("ches", "shes", "xes", "sses")):
            w = w[:-2]
        elif w.endswith("s") and not w.endswith("ss"):
            w = w[:-1]
        out.add(w)
    return out


def _ranked(session, state: str) -> str:
    """The app tools that share the most words with the instruction and the stage's work, at most RANKED."""
    catalog = _catalogs.get(session)
    if not catalog or not enabled("mcprank"):
        return ""
    want = _words(getattr(session, "instruction", "") or "") | _words(STAGE_WORDS.get(state, ""))
    shared = {name: len(want & _words(f"{name} {about}")) for name, about in catalog.items()}
    top = [name for name in sorted(catalog, key=lambda n: -shared[n]) if shared[name]][:RANKED]
    return RANK_NOTE.format(names=", ".join(top)) if top else ""


def refusal(session, name: str, args: dict | None = None) -> str | None:
    """The answer to a reading tool called in the issue stage, or while turns are write-only, or None to run the
    tool; never raises."""
    try:
        run = _runs.get(session)
        if run is None:
            return None
        if enabled("scoped") and run.governor.state == "issue" and name in SCOPED:
            trace.note(session, "scoped", name)
            return REFUSED.format(name=name)
        if name in ("write_file", "edit_file") and isinstance((args or {}).get("path"), str):
            run.wrote.add(posixpath.normpath(args["path"]))
        if run.write_only is not None and _reads(session, run, name, args or {}):
            run.refused += 1
            trace.note(session, "escalate", f"refused {name}")
            return WRITE_ONLY.format(since=run.write_only[1])
        return None
    except Exception as exc:  # noqa: BLE001 - a tool that runs is better than a trial that ends
        _skipped(session, "stage scope", exc)
        return None


def _reads(session, run: Run, name: str, args: dict) -> bool:
    """Whether a tool call only reads: what write-only turns refuse. Reading a deliverable, a file in a
    deliverable's folder or a file the trial wrote is part of writing, so it is let through."""
    paths = _paths(session)
    if name == "read_file":
        path = posixpath.normpath(str(args.get("path") or "/"))
        near = any(path == p or path.startswith(p.rstrip("/") + "/") or _same_folder(path, p) for p in paths)
        return not (near or path in run.wrote)
    if name in WRITE_ONLY_CLOSED or name.startswith("kb_"):
        return True
    return name == "bash" and reads_only(str(args.get("command") or ""), paths)


def _same_folder(path: str, deliverable: str) -> bool:
    folder = posixpath.dirname(deliverable)
    return folder not in ("", "/") and posixpath.dirname(path) == folder


def reads_only(command: str, paths: list[str]) -> bool:
    """Whether a shell command only reads: every command in it is a known reader (READERS; `sed` without -i,
    `find` without an action that runs or writes), it redirects to no file but /dev/null, and it names no
    deliverable, its folder or its file name. Anything else might write or build, so it is let through."""
    for path in paths:
        names = (path, posixpath.dirname(path), posixpath.basename(path))
        if any(n and n != "/" and n in command for n in names):
            return False
    if any(target != "/dev/null" for target in _REDIRECT.findall(command)):
        return False
    for segment in _SEGMENTS.split(command):
        words = segment.split()
        while words and ("=" in words[0] and not words[0].startswith("-") or words[0] in WRAPPERS):
            words = words[1:]
            while words and (words[0].startswith("-") or words[0].isdigit()):
                words = words[1:]  # a wrapper's own flags and numbers
        if not words:
            continue
        first = words[0]
        if first not in READERS:
            return False
        if first == "sed" and any(w.startswith(("-i", "--in-place")) for w in words[1:]):
            return False
        if first == "find" and any(w in _FIND_ACTS for w in words[1:]):
            return False
    return True


def _skipped(session, what: str, exc: BaseException) -> None:
    """Says on stderr and in the trial's log that a step was left out, so a trial the states did nothing for
    is told apart from one they had no reason to act on."""
    print(f"ple: {what} skipped: {type(exc).__name__}: {exc}", file=sys.stderr, flush=True)
    trace.note(session, "skipped", f"{what}: {type(exc).__name__}: {exc}"[:200].rstrip(": "))


def start(session) -> Run | None:
    """Begins following the trial's budget, once; None when the states are off or the trial has no guard."""
    if not enabled("states") or guard.state_for(session) is None:
        return None
    run = _runs.get(session)
    if run is None:
        run = _runs[session] = Run(total_sec=_total_sec(session))
    return run


@functools.cache
def _profile(model: str, path: str | None) -> profiles.Profile | None:
    return profiles.load(model, path)


ROUTINE_TOOLS = {"read_file", "kb_search", "kb_read", "kb_table", "kb_refs", "kb_view_page", "kb_count", "mcp_find"}
READ_ONLY = {"ls", "cat", "head", "tail", "find", "wc", "grep", "egrep", "rg", "stat", "file", "pwd", "du", "tree"}
ROUTINE_TURNS = 2  # turns in a row that only list or read before a call drops to medium effort
STEP_STATES = ("compute", "check")


def _read_only(command: str) -> bool:
    """Whether a shell command only lists or prints: each part a listing or reading command, nothing written."""
    if re.search(r"(?<![<>&\d])>|>>|\btee\b|-delete|-exec|-ok\b|\$\(|`", command):
        return False
    parts = [p.split() for p in re.split(r"\|\||&&|[|;\n]", command)]
    return any(parts) and all(not words or words[0] in READ_ONLY for words in parts)


def _routine_call(call: dict) -> bool:
    fn = call.get("function") or {}
    if fn.get("name") in ROUTINE_TOOLS:
        return True
    if fn.get("name") != "bash":
        return False
    try:
        args = json.loads(fn.get("arguments") or "{}")
    except ValueError:
        return False
    return isinstance(args, dict) and _read_only(str(args.get("command") or ""))


def _routine_streak(messages: list) -> bool:
    """Whether the model's last turns each only listed or read files."""
    turns = [m for m in messages if isinstance(m, dict) and m.get("role") == "assistant"][-ROUTINE_TURNS:]
    return len(turns) == ROUTINE_TURNS and all(
        m.get("tool_calls") and all(_routine_call(c) for c in m["tool_calls"]) for m in turns
    )


def _effort(session, model: str, sent: dict, messages: list | None = None) -> str | None:
    run = _runs.get(session)
    default = sent.get("reasoning_effort")
    if run is None or not default or not enabled("effort") or not enabled("profile"):
        return None
    profile = _profile(model, os.environ.get("PLE_PROFILES"))
    level = None if profile is None else governor.effort_for(run.governor.state, profile.effort_levels, default)
    step = enabled("stepeffort") and run.governor.state in STEP_STATES and level == "high"
    if step and messages and _routine_streak(messages):
        level = governor.effort_for(run.governor.state, profile.effort_levels, default, wanted="medium") or level
    if level and level != run.effort:
        print(f"ple: effort: {level} ({run.governor.state})", file=sys.stderr, flush=True)
    run.effort = level
    return level


@contextlib.contextmanager
def effort(session, agent, model: str):
    """For one call of the agent loop, sends the reasoning effort the current state calls for in place of the
    configured one, when the model's profile marks that level ok; the configured one comes back afterwards,
    unless the endpoint refused effort meanwhile."""
    saved, level = agent.effort, None
    try:
        level = _effort(session, model, saved, getattr(agent, "messages", None))
    except Exception as exc:  # noqa: BLE001 - the call goes out with the configured effort
        _skipped(session, "effort", exc)
    if level:
        agent.effort = {"reasoning_effort": level}
    try:
        yield
    finally:
        if level and agent.effort:
            agent.effort = saved


def _total_sec(session) -> float | None:
    """The trial's whole time: what the task allows, or what is left now when the session does not say."""
    left = session.time_left()
    if left is None:
        return None
    limits = getattr(session, "limits", None)
    allowed = limits.get("agent_timeout_sec") if isinstance(limits, dict) else None
    if isinstance(allowed, (int, float)) and not isinstance(allowed, bool) and allowed >= left > 0:
        return float(allowed)
    return left if left > 0 else None


def _paths(session) -> list[str]:
    state = guard.state_for(session)
    return [d.path for d in state.manifest.deliverables] if state else []


def stage(session) -> str | None:
    """The trial's current stage, or None before the first brief."""
    run = _runs.get(session)
    return run.governor.state if run is not None else None


def _fingerprint(session) -> playbooks.Fingerprint:
    paths, state = _paths(session), guard.state_for(session)
    members = [f"{d.path}:{m}" for d in state.manifest.deliverables for m in d.members] if state else []
    shipped = [p for p in guard.task_files(session) if p not in paths]
    return playbooks.fingerprint(getattr(session, "instruction", "") or "", paths + members, shipped)


def _playbooks(session, run: Run) -> list[str]:
    """The playbooks for the task, picked once from its fingerprint; none with the `playbook` switch off."""
    if not enabled("playbook"):
        return []
    if run.playbooks is None:
        run.playbooks = []
        try:
            fp = _fingerprint(session)
            run.playbooks = playbooks.choose(fp)
            print(f"ple: playbook: {', '.join(run.playbooks)}", file=sys.stderr, flush=True)
            trace.note(session, "playbook", ", ".join(run.playbooks) + f" ({', '.join(fp.formats) or 'no files'})")
        except Exception as exc:  # noqa: BLE001 - the briefs go out without a playbook
            _skipped(session, "playbook", exc)
    return run.playbooks


def _play(session, run: Run, part: str) -> str:
    """The playbooks' sentences for one part of the run, with a leading space; empty without a playbook."""
    text = playbooks.lines(_playbooks(session, run), part)
    return " " + text if text else ""


def _limit(spend) -> float | None:
    """The trial's spend cap in US$; None without one, or for a model with no price."""
    return getattr(spend, "limit_usd", None) if getattr(spend, "priced", False) else None


def _spend_share(run: Run, spend) -> tuple[float | None, float | None]:
    """(US$ spent, US$ allowed) of the conversation's window; (None, None) without a priced cap."""
    if (limit := _limit(spend)) is None:
        return None, None
    end = limit if run.window.spend_to is None else run.window.spend_to
    return spend.spent_usd - run.window.spend_from, end - run.window.spend_from


def _time_share(session, run: Run) -> tuple[float | None, float | None]:
    """(seconds gone, seconds allowed) of the conversation's window; (None, None) without a deadline."""
    left = session.time_left()
    if run.total_sec is None or left is None:
        return None, None
    end = run.total_sec if run.window.sec_to is None else run.window.sec_to
    return run.total_sec - left - run.window.sec_from, end - run.window.sec_from


def _used(session, run: Run, spend) -> float | None:
    return governor.used(*_spend_share(run, spend), *_time_share(session, run))


def _of_trial(session, run: Run, spend) -> float:
    """The share of the whole trial's budget used, whatever part of it the conversation has; 0 when unknown."""
    return _used(session, Run(total_sec=run.total_sec), spend) or 0.0


def _allowance(limit: float | None, sec: float | None) -> str:
    """What a conversation may use, in words; empty when neither is known."""
    parts = [f"US${limit:.2f} of model spend"] if limit is not None else []
    if sec is not None:
        minutes = max(1, round(sec / 60))
        parts.append(f"about {minutes} minute{'' if minutes == 1 else 's'}")
    return " and ".join(parts)


def share_used(session, spend) -> float | None:
    """The share of the trial's budget used: the larger of the spend share and the time share. None when the
    states are off, or when the trial has neither a priced cap nor a deadline."""
    try:
        run = start(session)
        return _used(session, run, spend) if run else None
    except taskbridge.Cancelled:
        raise
    except Exception as exc:  # noqa: BLE001 - the loop must not end on a brief
        _skipped(session, "budget share", exc)
        return None


def schedule_note(session, spend) -> str:
    """The stages and what the trial may spend, to follow the instruction in the first message."""
    try:
        run = start(session)
        if run is None:
            return ""
        budget = _allowance(_spend_share(run, spend)[1], _time_share(session, run)[1])
        if not budget:
            return ""
        paths = _paths(session)
        note = SCHEDULE.format(budget=budget) + (KEEP_CURRENT if paths and enabled("standstill") else "")
        note += ("\n" + _play(session, run, "schedule").lstrip()).rstrip()
        return note + (f"\nDeliverables: {', '.join(paths)}" if paths else "")
    except taskbridge.Cancelled:
        raise
    except Exception as exc:  # noqa: BLE001 - the loop must not end on a brief
        _skipped(session, "schedule", exc)
        return ""


def budget_tag(session, spend) -> str:
    """A short line for the end of a tool result saying how much of the budget is used; empty when unknown."""
    used = share_used(session, spend)
    return "" if used is None else f"[{governor.percent(used)}% of the budget used]"


def deliver(messages: list[dict], brief: str, session=None) -> None:
    """Puts a brief where the model reads it next, keeping the conversation's turn order: at the end of the
    last tool result, or of a user message the loop has just added, and as a user message of its own
    otherwise. The loop adds a message between any two calls, so the last one has not been sent yet. With the
    trial's `session`, the conversation as the new state starts is kept to roll back to."""
    last = messages[-1] if messages else None
    joins = last is not None and (last.get("role") == "tool" or (last.get("role") == "user" and len(messages) > 2))
    if joins and isinstance(last.get("content"), str):
        last["content"] += "\n\n" + brief
    elif joins and isinstance(last.get("content"), list):  # a message of page images
        last["content"].append({"type": "text", "text": brief})
    else:
        messages.append({"role": "user", "content": brief})
    if session is not None:
        _keep(session, messages)


STAGE_COMPACT_STATES = ("compute", "check", "issue")
STAGE_COMPACT_MIN_TOKENS = 30_000  # a shorter conversation is not worth a notes call
DEFER_CEILING = 1.6  # with `draftfirst`, a compaction waits for the first version up to this times its point


def compact_due(
    session, prompt_tokens: int, regular: bool = False, limit: int | None = None, room: int | None = None
) -> bool:
    """Whether the loop compacts the conversation now: when `regular` (the context is full), and once on
    entering compute, check or issue, when it holds more than STAGE_COMPACT_MIN_TOKENS, so each later stage
    starts from the notes and the records rather than the whole reading. A regular compaction counts as the
    state's own, so the two never run back to back. With `draftfirst`, neither runs before the first version
    while the prompt is under DEFER_CEILING times `limit` (the regular compaction point) and under `room`, the
    largest prompt that still leaves a whole reply in a known context window: the first draft is written from
    the reading itself, not from notes on it. Never raises."""
    try:
        run = _runs.get(session)
        if run is not None and limit and _waits_for_draft(session, run, prompt_tokens, limit, regular, room):
            return False
        if not enabled("stagecompact") or run is None or run.checking:
            return regular
        state = run.governor.state
        if state not in STAGE_COMPACT_STATES or state in run.compacted:
            return regular
        if regular:
            run.compacted.add(state)
            return True
        if prompt_tokens <= STAGE_COMPACT_MIN_TOKENS:
            return False
        run.compacted.add(state)
        run.rebrief = True
        domain.digest_next_compaction(session)
        trace.note(session, "stagecompact", f"{state} at {prompt_tokens} tokens")
        return True
    except Exception as exc:  # noqa: BLE001 - the loop must not end on this
        _skipped(session, "stage compaction", exc)
        return regular


def _waits_for_draft(session, run: Run, prompt_tokens: int, limit: int, regular: bool, room: int | None) -> bool:
    """Whether a compaction that is due now waits for the first version."""
    state = run.governor.state
    staged = (
        enabled("stagecompact")
        and state in STAGE_COMPACT_STATES
        and state not in run.compacted
        and prompt_tokens > STAGE_COMPACT_MIN_TOKENS
    )
    if not (regular or staged) or not enabled("draftfirst") or run.first_version or not _paths(session):
        return False
    if prompt_tokens >= min(DEFER_CEILING * limit, room or DEFER_CEILING * limit):
        return False
    if not run.deferred:
        run.deferred = True
        trace.note(session, "compaction", "deferred until the first version")
    return True


def compacted(session, messages: list[dict], shrunk: bool = True) -> None:
    """After a compaction (`shrunk` when it changed the conversation): logged with the share of the budget it
    came at and whether the deliverables had a first version; after a stage compaction, the state's brief, put
    back where the model reads it next when the notes replaced the turn that carried it. Never raises."""
    try:
        run = _runs.get(session)
        if run is not None and shrunk:
            first = "yes" if run.first_version else "no"
            trace.note(session, "compaction", f"at {governor.percent(run.used)}%, first version: {first}")
        if run is None or not run.rebrief:
            return
        run.rebrief = False
        if run.brief and not any(run.brief in str(m.get("content")) for m in messages):
            deliver(messages, run.brief)
            trace.note(session, "stagecompact", "brief put back")
    except Exception as exc:  # noqa: BLE001 - the loop must not end on this
        _skipped(session, "brief after a compaction", exc)


ROLLBACKS = 2  # a trial rolls back at most this many times
SNAPSHOT_MAX_BYTES = 100_000_000  # a larger conversation is not copied again: the last smaller copy stays
ROLLBACK_MIN_SEC = 180  # and only with this much time left


ROLLED_BACK = (
    "A model call failed ({error}), so the conversation went back to the start of the current stage; the work"
    " since then is not in it, but the files are as you left them.{files}{actions} Read the deliverables before you"
    " change them."
)


@dataclass
class _Rollback:
    snapshot: list[dict]
    count: int = 0
    pending: bool = False
    note: str = ""  # what the model is told when the conversation goes back


_rollbacks: "weakref.WeakKeyDictionary[Any, _Rollback]" = weakref.WeakKeyDictionary()


def _keep(session, messages: list[dict]) -> None:
    """Keeps a copy of the conversation as the last good state; never raises."""
    if not enabled("rollback"):
        return
    try:
        size = len(json.dumps(messages, default=str))
        if size > SNAPSHOT_MAX_BYTES:
            _skipped(session, "snapshot", ValueError(f"{size} bytes, over {SNAPSHOT_MAX_BYTES}"))
            return
        kept = copy.deepcopy(messages)
        if (state := _rollbacks.get(session)) is None:
            _rollbacks[session] = _Rollback(kept)
        else:
            state.snapshot = kept
    except Exception as exc:  # noqa: BLE001 - the trial goes on without a new snapshot
        _skipped(session, "snapshot", exc)


def restore(session, fresh: list[dict]) -> list[dict]:
    """The conversation to start the loop with: the last good state after a rollback, else `fresh`, which is
    kept as the first snapshot."""
    state = _rollbacks.get(session)
    if state is not None and state.pending:
        state.pending = False
        messages = copy.deepcopy(state.snapshot)
        if state.note:
            deliver(messages, state.note)
        return messages
    _keep(session, fresh)
    return fresh


_margins: "weakref.WeakKeyDictionary[Any, float]" = weakref.WeakKeyDictionary()


def summary_margin(session, computed: float) -> float:
    """The time the loop keeps for the final summary: `computed` from the time left, except after a rollback,
    which keeps the first run's, so a loop that starts again late still leaves its summary the same room."""
    if resuming(session) and session in _margins:
        return _margins[session]
    _margins[session] = computed
    return computed


def resuming(session) -> bool:
    """Whether the loop is about to start again after a rollback, keeping the tools and servers it has."""
    state = _rollbacks.get(session)
    return state is not None and state.pending


async def _rollback_note(session, exc: Exception) -> str:
    """What went back and what stayed: the error, the deliverables on disk and the app actions already done."""
    error = f"{type(exc).__name__}: {exc}"[:160]
    try:
        found = await guard.stamps(session)
        files = f" Deliverables on disk now: {', '.join(found)}." if found else ""
        done = actions.done(session)
        acts = f" App actions already done, not to be done again: {'; '.join(done)}." if done else ""
    except taskbridge.Cancelled:
        raise
    except Exception as exc2:  # noqa: BLE001 - the note goes out without the lists
        _skipped(session, "rollback note", exc2)
        files = acts = ""
    return ROLLED_BACK.format(error=error, files=files, actions=acts)


def _may_roll_back(session) -> bool:
    state = _rollbacks.get(session)
    if not enabled("rollback") or state is None or state.count >= ROLLBACKS or session.cancelled.is_set():
        return False
    left = session.time_left()
    return left is None or left > ROLLBACK_MIN_SEC


async def with_rollback(session, run) -> str:
    """Runs the agent loop; a failure other than a cancel goes back to the last state's conversation and runs it
    again, at most ROLLBACKS times and only with time left, instead of ending the trial."""
    while True:
        try:
            return await run()
        except taskbridge.Cancelled:
            raise
        except Exception as exc:
            try:
                again = _may_roll_back(session)
            except Exception:  # noqa: BLE001 - the failure stands as it was
                again = False
            if not again:
                raise
            state = _rollbacks[session]
            state.count, state.pending = state.count + 1, True
            state.note = await _rollback_note(session, exc)
            what = f"{type(exc).__name__}: {exc}"[:200]
            print(f"ple: rollback {state.count}: {what}", file=sys.stderr, flush=True)
            trace.note(session, "rollback", what)


def _leave_room(session, agent) -> None:
    """Ends the first conversation's window early when an independent check is to follow it: never for a task
    without a deliverable path, nor in a stage-level run. A trial so short that the check's share of its time
    would not hold one keeps that time, and has a check only when the first conversation ends early."""
    try:
        run = start(session) if enabled("independent") and not os.environ.get("PLE_STOP_AFTER", "").strip() else None
        if run is None or not _paths(session):
            return
        limit, total, part = _limit(agent.spend), run.total_sec, 1 - CHECK_SHARE
        holds = total is not None and CHECK_SHARE * total >= agent.finish_margin + OPEN_SEC + CHECK_MIN_SEC
        run.window = Window(
            spend_to=None if limit is None else part * limit,
            sec_to=part * total if holds else None,
        )
        run.to_check = True
    except Exception as exc:  # noqa: BLE001 - the trial runs without the check
        _skipped(session, "independent check", exc)


def _no_room(session, spend) -> str:
    """Why too little of the budget is left for a check; empty when there is enough."""
    limit, left = _limit(spend), session.time_left()
    if limit and governor.STOP_AT - spend.spent_usd / limit < CHECK_MIN_SHARE:
        return f"{governor.percent(max(0.0, 1 - spend.spent_usd / limit))}% of the cap left"
    if left is not None and left < _margins.get(session, 0.0) + CHECK_MIN_SEC:
        return f"{int(left)} s left"
    return ""


def _check_window(session, run: Run, spend) -> Window:
    """The check's window: from where the trial stands, CHECK_SHARE of the cap and of the time, or what is left.
    It ends no later than a trial without a check stops, so that the closing summary still fits under the cap."""
    limit, left = _limit(spend), session.time_left()
    gone = run.total_sec - left if run.total_sec is not None and left is not None else None
    return Window(
        spend.spent_usd if limit is not None else 0.0,
        None if limit is None else min(governor.STOP_AT * limit, spend.spent_usd + CHECK_SHARE * limit),
        gone or 0.0,
        None if gone is None else min(run.total_sec, gone + CHECK_SHARE * run.total_sec),
    )


async def _texts(session, lines) -> dict[str, str]:
    """The deliverables' text for the check's opening; empty when it cannot be read in time, and the model then
    opens the files itself."""
    left = session.time_left()
    box = TEXTS_SEC if left is None else min(TEXTS_SEC, left / 4)
    try:
        return await asyncio.wait_for(domain.deliverable_texts(session, lines), box)
    except taskbridge.Cancelled:
        raise
    except Exception as exc:  # noqa: BLE001 - a check that opens the files is better than none
        _skipped(session, "the deliverables' text", exc)
        return {}


async def _open_check(session, agent, text: str) -> bool:
    """Sets the loop up to start again as the independent check of what the first conversation, which ended with
    `text`, left; False, with the reason logged, when there is nothing to check or too little left."""
    run = _runs.get(session)
    if run is None or not run.to_check or session.cancelled.is_set():
        return False
    session.final_message = text  # it stands until the check has an answer of its own
    await last_look(session, agent.spend)  # what the last round of tools wrote is the first conversation's
    if why := _no_room(session, agent.spend):
        trace.note(session, "independent", f"skipped: {why}")
        return False
    lines = await guard.read_back(session)
    if not lines:
        trace.note(session, "independent", "skipped: the deliverables were not read")
        return False
    texts = await _texts(session, lines)
    kept = await guard.keep_copies(session)
    if not kept and any(line.state != "missing" for line in lines):
        trace.note(session, "independent", "skipped: the deliverables could not be copied")
        return False
    stamps = await guard.stamps(session)
    if why := _no_room(session, agent.spend):  # reading and copying the files took time
        trace.note(session, "independent", f"skipped: {why}")
        await guard.drop_copies(session, kept)
        return False
    second = Run(
        governor=Governor(state="check"),
        window=_check_window(session, run, agent.spend),
        checking=True,
        began=stamps,
        kept=kept,
        summary=text,
        total_sec=run.total_sec,
        first_version=run.first_version,
        stamps=stamps,
        as_of=stamps,
        written=run.written,
        playbooks=run.playbooks,
    )
    budget = _allowance(_spend_share(second, agent.spend)[1], _time_share(session, second)[1])
    task = session.instruction + domain.intake_note(session) + guard.container_note(session, placeholders=False)
    opening = independent.opening(
        task,
        lines,
        texts,
        text,
        budget,
        stopped=bool(run.stopped),
        has_apps=bool(getattr(session, "mcp_servers", None)),
        done=actions.done(session),
        open_actions=actions.note(session),
    )
    messages = [agent.messages[0], {"role": "user", "content": opening}]
    _runs[session] = second
    _rollbacks[session] = _Rollback(copy.deepcopy(messages), pending=True)
    # the size of the conversation left behind, a compaction it held back and the outputs it saved end here
    agent.prompt_tokens = 0
    closing.settle(agent, True)
    keepreads.new_conversation(session)
    trace.new_conversation(session)
    cap = "" if _limit(agent.spend) is None else f" at ${agent.spend.spent_usd:.2f} of ${agent.spend.limit_usd:.2f}"
    found = len(independent.found_registers(lines))
    trace.note(session, "independent", f"started{cap}, {len(lines)} deliverables, {found} registers")
    return True


def _changed_since(run: Run, now: dict | None) -> list[str]:
    """The names of the deliverables that differ, as `now` stamps them, from when the check's last whole summary
    was written, less those that were put back or could not be."""
    if now is None or run.as_of is None:
        return []
    return [
        posixpath.basename(path.rstrip("/"))
        for path, stamp in now.items()
        if run.as_of.get(path) != stamp and not any(b == path or b.startswith(path.rstrip("/") + "/") for b in run.back)
    ]


async def _put_back(session, run: Run) -> None:
    """Puts back what the check left worse, unless that was done since its last call."""
    if not run.compared:
        back, run.compared = await guard.put_back(session, run.kept, run.finished)
        run.back.update((put.path, put) for put in back)


def _final(run: Run, first: str, answer: str, now: dict | None) -> str:
    """The trial's final message after the check, with the deliverables as `now` stamps them: its `answer`, or the
    last whole summary, which may be the `first` conversation's; then what became of the files since."""
    text = independent.final_message(run.summary, answer, _changed_since(run, now))
    known = run.told if answer else {}
    back = [put for path, put in run.back.items() if known.get(path) != put]
    return text + independent.after_the_check(back, bool(answer) or run.summary != first)


async def _after_check(session, run: Run, first: str, answer: str) -> str:
    """Puts back what the check left worse and returns the trial's final message: the check's `answer`, "" when it
    failed, or the last whole summary when the answer is no more than a remark or was cut off. `first` is the
    first conversation's summary."""
    if answer == run.summary or (answer == session.final_message and not run.finished):
        answer = ""  # a closing call that was cut off leaves the words it had streamed as the final message
    session.final_message = _final(run, first, answer, None)  # should a cancel come now
    await _put_back(session, run)
    text = session.final_message = _final(run, first, answer, await guard.stamps(session))
    if run.compared:
        await guard.drop_copies(session, run.kept)
    return text


async def checked(session, agent) -> str:
    """Runs the agent loop and then, on what it left, the independent check: the same loop from a new opening
    message. Returns the final message: the check's, or the first conversation's when there was no check or it
    failed."""
    _leave_room(session, agent)
    text = await with_rollback(session, agent.run)
    try:
        opened = await _open_check(session, agent, text)
    except taskbridge.Cancelled:
        raise
    except Exception as exc:  # noqa: BLE001 - the work stands as it is
        _skipped(session, "independent check", exc)
        opened = False
    if not opened:
        return text
    run = _runs[session]
    try:
        answer = await with_rollback(session, agent.run)
    except (taskbridge.Cancelled, asyncio.CancelledError):
        # the container no longer answers, so the files are named as they were last seen
        session.final_message = _final(run, text, "", run.stamps)
        raise
    except Exception as exc:  # noqa: BLE001 - what it corrected stays, and the first summary stands
        _skipped(session, "independent check", exc)
        answer = ""
    try:
        return await _after_check(session, run, text, answer)
    except taskbridge.Cancelled:
        raise
    except Exception as exc:  # noqa: BLE001 - the files stay as they are, and the last whole summary stands
        _skipped(session, "end of the independent check", exc)
        return run.summary


def _records_requirements(session) -> bool:
    return any(spec.get("function", {}).get("name") == "requirement" for spec in domain.tool_specs(session))


async def _problems(session, run: Run, sources: bool = True) -> str | None:
    """What the checks find now, unless the model has been sent the same list as often as is useful. Without
    `sources` the source check is left out: at QA its lines would send the trial back for values the model's
    own working brings in."""
    found = await guard.check_note(session, coverage=False, sources=sources)
    if found and run.sent[found] >= MAX_SAME_NOTE:
        return None
    return found


def _sending(run: Run, problems: str | None, *more: str) -> str:
    """One message from its parts, counting the list of problems as sent."""
    if problems:
        run.sent[problems] += 1
    return "\n\n".join(part for part in (*more[:1], problems, *more[1:]) if part)


def _standstill_since(run: Run, used: float, read: bool) -> int | None:
    """The percent of the budget at which the deliverables last changed, when they were read just now and have
    stood still since."""
    if not read or not enabled("standstill") or not run.governor.stood_still(used):
        return None
    return governor.percent(run.governor.changed_at)


def _basis_back(session, run: Run, used: float) -> str | None:
    """Sends the task back to basis once, when it would leave with a hard requirement that has no limit or an
    ask with a number that no requirement restates; None when the basis is settled or no return is left."""
    if not enabled("exitchecks") or run.governor.returns.get("basis"):
        return None
    gaps = domain.basis_gaps(session)
    if not gaps or not run.governor.back("basis", used):
        return None
    run.held = ("basis", used + BASIS_RETURN_SHARE)
    run.governor.delay += BASIS_RETURN_SHARE  # the first version is due that much later
    trace.note(session, "return", f"basis, {len(gaps)} gaps")
    until = governor.percent(run.held[1])
    return BASIS_BACK.format(used=governor.percent(used), gaps="; ".join(gaps), until=until) + _ranked(session, "basis")


def _documents_back(session, run: Run, used: float) -> str | None:
    """Sends the task back to document control once, when it would leave with versions whose current one is not
    settled; None when the current set is clear or no return is left."""
    if not enabled("docexit") or run.governor.returns.get("documents"):
        return None
    gaps = domain.documents_gaps(session)
    if not gaps or not run.governor.back("documents", used):
        return None
    run.held = ("documents", used + DOCS_RETURN_SHARE)
    run.governor.delay += DOCS_RETURN_SHARE
    trace.note(session, "return", f"documents, {len(gaps)} open")
    until = governor.percent(run.held[1])
    return DOCS_BACK.format(used=governor.percent(used), gaps="; ".join(gaps), until=until)


async def _check_back(session, run: Run, used: float) -> str | None:
    """Sends the task back to the check once, when it would leave with hard requirements never checked; None
    when every one has a result or no return is left."""
    if not enabled("checkexit") or run.governor.returns.get("check"):
        return None
    gaps = await domain.never_checked(session, CHECK_BOX_SEC)
    if not gaps or not run.governor.back("check", used, need=CHECK_RETURN_SHARE):
        return None
    run.held = ("check", used + CHECK_RETURN_SHARE)
    trace.note(session, "return", f"check, {len(gaps)} unchecked")
    until = governor.percent(run.held[1])
    return CHECK_BACK.format(used=governor.percent(used), gaps="; ".join(gaps), until=until)


async def _brief(
    session, run: Run, state: str, used: float, paths: list[str], missing: list[str], read: bool
) -> str | None:
    brief = await _stage_brief(session, run, state, used, paths, missing, read)
    brief = brief + _ranked(session, state) if brief else brief
    run.brief = brief or ""
    return brief


async def _stage_brief(
    session, run: Run, state: str, used: float, paths: list[str], missing: list[str], read: bool
) -> str | None:
    pct = governor.percent(used)
    since = _standstill_since(run, used, read)
    if state == "basis":
        return BASIS.format(used=pct) + (BASIS_RECORD if _records_requirements(session) else "")
    if state == "compute":
        live = bool(paths) and enabled("standstill")
        if run.first_version:
            return IMPROVE.format(used=pct) + (LIVE_HINT if live else "") + _play(session, run, "compute")
        brief = COMPUTE.format(used=pct, paths=": " + ", ".join(paths) if paths else "") + (BUILD_HINT if live else "")
        return brief + _play(session, run, "compute")
    if state == "check":
        trace.note(session, "check-note", f"at {pct}%")
        brief = CHECK.format(used=pct) + (CHECK_STANDSTILL.format(since=since) if since is not None else "")
        brief += _play(session, run, "check") + _review(session, run, paths)
        if clean := await _clean_reading(session, run):
            brief += "\n\n" + clean
        problems = await _problems(session, run)
        return _sending(run, problems, brief, guard.coverage_once(session), await _ask_review(session, paths))
    if state == "qa":
        problems = await _problems(session, run, sources=False)
        if not problems:
            return None
        trace.note(session, "check-note", f"qa at {pct}%")
        return _sending(run, problems, QA)
    if state == "issue":
        trace.note(session, "issue", f"{pct}%, missing {len(missing)}")
        brief = ISSUE.format(used=pct, paths=": " + ", ".join(paths) if paths else "")
        if missing:
            brief += ISSUE_MISSING.format(missing=", ".join(missing))
        if since is not None:
            brief += ISSUE_STANDSTILL.format(since=since)
        return brief + ISSUE_END
    return None


async def _ask_review(session, paths: list[str]) -> str:
    """The ask review of the deliverables as the last audit read them, once a trial; empty when it says
    nothing, `asks` is off, or reading the deliverables fails. Never raises except on cancellation."""
    if not enabled("asks"):
        return ""
    try:
        texts = await guard.deliverable_texts(session)
        shipped = [f for f in guard.task_files(session) if f not in set(paths)]
        return await asks.brief(session, texts, shipped)
    except taskbridge.Cancelled:
        raise
    except Exception as exc:  # noqa: BLE001 - the check note goes on without the review
        _skipped(session, "ask review", exc)
        return ""


async def _clean_reading(session, run: Run) -> str:
    """The requirements a clean pass reads differently, once per trial; empty when none or already done."""
    if run.reextracted or not enabled("reextract"):
        return ""
    run.reextracted = True
    return await reextract.run(session)


def _review(session, run: Run, paths: list[str]) -> str:
    """The review brief for the memo deliverables, once per trial; empty without a memo."""
    memos = [p for p in paths if p.lower().endswith(MEMO_FORMATS)]
    if run.reviewed or not memos or not enabled("review"):
        return ""
    run.reviewed = True
    trace.note(session, "review", ", ".join(memos))
    return "\n\n" + REVIEW.format(memos=", ".join(memos))


def _new_version(session, run: Run, used: float) -> None:
    run.governor.seen_change(used)
    trace.note(session, "version", f"at {governor.percent(run.at)}%")
    _changed(session, run)


def _changed(session, run: Run) -> None:
    """The deliverables changed: the nudges start counting again and write-only turns end."""
    run.nudged = 0
    if run.write_only is not None:
        run.write_only, run.refused = None, 0
        trace.note(session, "escalate", "ended (new version)")


def _nudge(session, run: Run, used: float, note: str) -> str:
    """A reminder or standstill note; the second in a row with no change makes the next turns write-only."""
    run.nudged += 1
    if not enabled("escalate") or run.nudged < 2 or run.write_only is not None:
        return note
    run.nudged, run.refused = 0, 0
    run.write_only = (used, governor.percent(used))
    trace.note(session, "escalate", f"at {governor.percent(used)}%")
    return note + ESCALATED


def _write_only_ends(session, run: Run, used: float) -> None:
    """Ends write-only turns after their share of the budget or their refusals."""
    if run.write_only is None:
        return
    why = (
        "share" if used + 1e-9 >= run.write_only[0] + ESCALATE_FOR else "refusals" if run.refused >= MAX_REFUSED else ""
    )
    if why:
        run.write_only, run.refused = None, 0
        trace.note(session, "escalate", f"ended ({why})")


def _watching(paths: list[str]) -> bool:
    """Whether to follow the deliverables' changes: for the standstill notes, or for the trial's log alone."""
    return bool(paths) and (enabled("standstill") or enabled("trace"))


async def _first_version(session, run: Run, used: float) -> list[str]:
    """Looks for a first version of every deliverable and notes it when it is there; returns what is missing."""
    written, missing = await guard.first_versions(session)
    if len(written) > run.written:  # one more deliverable exists: a change, short of a first version
        run.written = len(written)
        _changed(session, run)
    if written and not missing:
        run.first_version = True
        trace.note(session, "first-version", f"at {governor.percent(run.at)}%")
        if _watching(_paths(session)):
            run.stamps = await guard.stamps(session)
            _new_version(session, run, used)
    return missing


async def _see(session, run: Run, used: float) -> bool:
    """Reads the deliverables and notes a new version when they changed; False when they could not be read."""
    now = await guard.stamps(session)
    if now is None:
        return False
    # a deliverable that went away is not a new version; its return will be
    if run.stamps is not None and now != run.stamps and now.keys() >= run.stamps.keys():
        _new_version(session, run, used)
    run.stamps = now
    return True


async def _check_call(session, run: Run, used: float | None) -> str | None:
    """Before a call of the independent check: follows its versions for the log and tells it once to finish."""
    session.final_message = run.summary  # a remark beside a tool call is not the trial's answer
    run.compared = False  # the files may change again
    if used is None:
        return None
    run.used = used
    if not run.first_version:
        await _first_version(session, run, used)
    elif _watching(_paths(session)):
        await _see(session, run, used)
    if run.wrapped or used + 1e-9 < CHECK_WRAP_AT:
        return None
    run.wrapped = True
    trace.note(session, "independent", f"told to finish at {governor.percent(used)}%")
    return independent.WRAP_UP.format(used=governor.percent(used))


async def _before_call(session, spend) -> str | None:
    run = start(session)
    used = _used(session, run, spend) if run else None
    if run is not None:
        run.at = _of_trial(session, run, spend)
    if run is not None and run.checking:
        return await _check_call(session, run, used)
    if used is None:
        return None
    run.used = used
    pct = governor.percent(used)
    paths = _paths(session)
    missing: list[str] = []
    read = False  # whether the deliverables were read on this call: not knowing is not a standstill
    if paths and not run.first_version:
        missing = await _first_version(session, run, used)
    elif _watching(paths):
        read = await _see(session, run, used)
    _write_only_ends(session, run, used)
    if run.held is not None and run.governor.state == run.held[0]:
        if used + 1e-9 < run.held[1]:
            return None
        returned, run.held = run.held[0], None
        moved = governor.STATES[governor.STATES.index(returned) + 1]
        run.governor.advance(moved)
        if moved == "compute":
            run.governor.compute_at = used
        trace.note(session, "state", f"{moved} at {pct}% (after the {returned} return)")
        if _halts(session, run, moved):
            return None
        return await _brief(session, run, moved, used, paths, missing, read)
    run.held = None
    if moved := run.governor.catch_up(used):
        if moved == "basis" and (back := _documents_back(session, run, used)):
            return back
        if moved == "compute" and (back := _basis_back(session, run, used)):
            return back
        if moved == "qa" and (back := await _check_back(session, run, used)):
            return back
        trace.note(session, "state", f"{moved} at {pct}% (budget)")
        if _halts(session, run, moved):
            return None
        return await _brief(session, run, moved, used, paths, missing, read)
    if run.governor.state == "compute" and missing and run.governor.reminder_due(used):
        trace.note(session, "first-version-late", f"{pct}%, missing {len(missing)}")
        return _nudge(session, run, used, REMINDER.format(used=pct, missing=", ".join(missing)))
    if read and enabled("standstill") and run.governor.standstill_due(used):
        since = governor.percent(run.governor.changed_at)
        trace.note(session, "standstill", f"{pct}%, unchanged since {since}%")
        return _nudge(session, run, used, STANDSTILL.format(used=pct, since=since))
    if run.governor.state == "compute" and enabled("plateau") and (note := await _plateau(session, run)):
        return note
    if run.governor.state == "compute" and enabled("closure") and not run.closed:
        return await _closed(session, run)
    return None


def _halts(session, run: Run, moved: str) -> bool:
    """Whether a stage-level run ends here: `PLE_STOP_AFTER` names a stage and the trial has moved past it.
    The trial then ends with its summary and its records, as at the spend cap."""
    stage = os.environ.get("PLE_STOP_AFTER", "").strip()
    if stage not in governor.STATES or governor.STATES.index(moved) <= governor.STATES.index(stage):
        return False
    run.halted = stage
    trace.note(session, "stop", f"after {stage}")
    return True


def halted(session) -> str | None:
    """The stage a stage-level run has just ended after, or None; never raises."""
    run = _runs.get(session)
    return run.halted if run is not None else None


async def _plateau(session, run: Run) -> str | None:
    """The stop note for the first objective whose last three passes improved less than 1%, once each."""
    for name, objective in (await domain.objectives(session)).items():
        if name not in run.plateaued and governor.plateau(objective.sense, objective.values):
            run.plateaued.add(name)
            last = ", ".join(f"{v:g}" for v in objective.values[-3:])
            trace.note(session, "plateau", f"{name}: {last}")
            closure = await domain.closure(session)
            if closure is not None and not closure[0]:
                return PLATEAU_OPEN.format(name=name, values=last, open="; ".join(closure[1][:4]))
            return PLATEAU.format(name=name, values=last)
    return None


async def _closed(session, run: Run) -> str | None:
    """The stop note, once, when every deliverable has a first version, every hard requirement passes its check
    and no objective is being refined (one that was told to stop counts as done); never on a memo, which a reader
    grades past its checks."""
    refining = [name for name in await domain.objectives(session) if name not in run.plateaued]
    if (_paths(session) and not run.first_version) or refining:
        return None
    fp = _fingerprint(session)
    if fp.memo or fp.review:
        return None
    closure = await domain.closure(session)
    if closure is None or not closure[0]:
        return None
    run.closed = True
    trace.note(session, "closed")
    return CLOSED


async def _last_look(session, spend) -> None:
    run = _runs.get(session)
    paths = _paths(session)
    if run is None or not enabled("trace") or not _watching(paths) or session.cancelled.is_set():
        return
    used = _used(session, run, spend)
    if used is None:
        return
    run.at = _of_trial(session, run, spend)
    if run.first_version:
        await _see(session, run, used)
    else:
        await _first_version(session, run, used)


async def last_look(session, spend) -> None:
    """Notes, for the trial's log, a change to the deliverables made after the last model call, as the loop
    ends. Never raises and never takes long: it also runs while a trial is being cancelled."""
    try:
        await asyncio.wait_for(_last_look(session, spend), LAST_LOOK_SEC)
    except Exception:  # noqa: BLE001, S110 - a log line is worth less than the trial
        pass


async def before_call(session, spend) -> str | None:
    """The brief to give the model before its next call, or None: the next state's brief when the budget share
    calls for it, a reminder while a first version of the deliverables is late, or a note that the deliverables
    have stood still."""
    try:
        return await _before_call(session, spend)
    except taskbridge.Cancelled:
        raise
    except Exception as exc:  # noqa: BLE001 - the loop must not end on a brief
        _skipped(session, "brief", exc)
        return None


def _sent_back(run: Run, used: float) -> bool:
    """Whether an answer that came with nothing delivered goes back to compute: freely while a first version is
    not yet due, and as a counted return after that."""
    return (enabled("sendback") and run.governor.back_early(used)) or run.governor.back("compute", used)


async def _check_answer(session, run: Run, may_ask: bool, said: bool) -> str | None:
    """Keeps an answer of the independent check that stands for the whole work; without one `said`, the model has
    only had empty turns. Returns what to send back, once: the problems an automatic look finds in the files,
    files that lost most of what they held, and a request for the whole summary."""
    answer, now = session.final_message, await guard.stamps(session)
    whole = said and independent.stands(answer, run.summary)
    if whole:
        run.summary, run.as_of = answer, now
    if run.answered or not may_ask:
        return None
    run.answered = True
    found = [
        await guard.check_note(session, coverage=False, sources=False),
        independent.shrunk(run.began, now, run.kept),
    ]
    found = [part for part in found if part]
    if not whole:
        found.append(independent.ASK_WHOLE)
    elif found:
        found.append(independent.ASK_AGAIN)
    if found:
        trace.note(session, "check-note", "independent check")
    return "\n\n".join(found) or None


async def _on_text(session, run: Run, spend, said: bool) -> str | None:
    left = session.time_left()
    may_ask = enabled("nudge") and (left is None or left > guard.NUDGE_MIN_SEC)
    if run.checking:
        return await _check_answer(session, run, may_ask, said)
    if not may_ask:
        return None
    share = _used(session, run, spend)
    used = 0.0 if share is None else share  # with no budget to measure, only the caps limit returns
    at = "" if share is None else f" at {governor.percent(share)}%"
    state = run.governor.state
    if state in ("documents", "basis", "compute"):
        missing = [] if run.first_version else (await guard.first_versions(session))[1]
        if missing and _sent_back(run, used):
            trace.note(session, "return", "compute, nothing delivered")
            if _halts(session, run, run.governor.state):  # the answer ends a stage-level run
                return None
            return NOTHING_DELIVERED.format(missing=", ".join(missing))
        run.governor.advance("check")
        trace.note(session, "state", f"check{at} (answer)")
        if _halts(session, run, "check"):
            return None
        clean = await _clean_reading(session, run)
        problems = await _problems(session, run)
        review = await _ask_review(session, _paths(session))
        note = _sending(run, problems, clean, guard.coverage_once(session), review)
        if note:
            trace.note(session, "check-note", f"answer{at}")
        return note or None
    if state == "check":
        run.governor.advance("qa")
        trace.note(session, "state", f"qa{at} (answer)")
        if _halts(session, run, "qa"):
            return None
        problems = await _problems(session, run, sources=False)
        if problems and run.governor.back("compute", used):
            trace.note(session, "return", "compute, QA")
            return _sending(run, problems, QA)
    return None


async def on_text(session, spend, said: bool = True) -> str | None:
    """What to send when the model answers in text instead of calling a tool, or None to let it finish: the
    deliverables it has not written, what the checks find, or what they still find after a fix. `said` is False
    when it ends on empty turns instead."""
    run = None
    try:
        run = start(session)
        if run is not None:
            note = await _on_text(session, run, spend, said)
            run.finished = note is None and said
            return note
    except taskbridge.Cancelled:
        raise
    except Exception as exc:  # noqa: BLE001 - the loop must not end on a brief
        _skipped(session, "answer check", exc)
        if run is not None and run.checking:
            run.finished = said
            return None
    return await guard.pre_finish_check(session)


async def _check_closing(session, run: Run) -> str:
    """What to add to the request for the final summary when the budget ends the independent check: that it takes
    the place of the first one, and which files went back to how they stood before the check."""
    session.final_message = run.summary
    await _put_back(session, run)
    run.told = dict(run.back)
    return independent.closing(run.back.values())


async def _summary_note(session) -> str:
    run = start(session)
    if run is None:
        return ""
    said = await _check_closing(session, run) if run.checking else independent.NOT_DONE if run.to_check else ""
    left = session.time_left()
    if run.first_version or (left is not None and left <= guard.NUDGE_MIN_SEC):
        return said
    missing = await guard.missing_deliverables(session)
    if not missing:
        return said
    trace.note(session, "summary-missing", str(len(missing)))
    return said + NOT_WRITTEN.format(missing=", ".join(missing))


async def summary_note(session) -> str:
    """What to add to the request for the final summary: the deliverables that were never written, looked up
    now, so that the summary does not describe them as delivered. Empty when a first version of each was seen,
    when the container does not answer, when too little time is left to look, or when the states are off."""
    try:
        return await _summary_note(session)
    except taskbridge.Cancelled:
        raise
    except Exception as exc:  # noqa: BLE001 - the loop must not end on a brief
        _skipped(session, "summary note", exc)
        return ""


def out_of_budget(session, spend) -> bool:
    """Whether the task should stop and give its summary now. With the states on that is at the end of the
    issue share of the spend, or at the spend cap's own point when the `cache` switch is off; the loop's own
    margin still ends a trial that runs out of time."""
    try:
        run = start(session)
        if run is None:
            return spend.exhausted()
        spent, limit = _spend_share(run, spend)
        share = spent / limit if spent is not None and limit > 0 else 0.0
        # without the cache the summary call prices the whole conversation again, so it keeps the wider margin
        why = "spend" if share + 1e-9 >= (governor.STOP_AT if enabled("cache") else WRAP_UP_SHARE) else ""
        if not why and run.window.sec_to is not None:  # the trial's own end is the loop's to watch
            gone, allowed = _time_share(session, run)
            if gone is not None and gone >= allowed:
                why, share = "time", gone / allowed if allowed > 0 else 1.0
        if why and not run.stopped:
            run.stopped = why
            trace.note(session, "stop", f"{governor.percent(share)}%")
        return bool(why)
    except taskbridge.Cancelled:
        raise
    except Exception as exc:  # noqa: BLE001 - the loop must not end on a brief
        _skipped(session, "budget stop", exc)
        return spend.exhausted()


def stop_line(session, spend) -> str:
    """What the trial's log says when `out_of_budget` stops the loop: the trial's spend cap, or only the share of
    one of its two conversations."""
    run, limit = _runs.get(session), _limit(spend)
    if limit is None or (run is not None and run.stopped == "time"):
        return "ple: this conversation's share of the time is used"
    end = None if run is None else run.window.spend_to
    if end is None or end + 1e-9 >= governor.STOP_AT * limit:
        return f"ple: spend cap reached: ${spend.spent_usd:.2f} of ${limit:.2f}"
    spent, allowed = _spend_share(run, spend)
    return f"ple: this conversation's share is used: ${spent:.2f} of ${allowed:.2f}"


def stop_reason(session) -> str:
    """What the model is told when `out_of_budget` stops the loop."""
    run = _runs.get(session)
    return TIME_IS_UP if run is not None and run.stopped == "time" else SPEND_IS_UP


def at_cap(session, spend) -> bool:
    """Whether the loop ended on its budget rather than on the trial's time: the summary is then asked for with
    the tools left on, so the prompt cache holds."""
    run = _runs.get(session)
    return spend.exhausted() or (run is not None and bool(run.stopped))
