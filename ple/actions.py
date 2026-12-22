"""Actions the instruction asks for in the task's apps (send, post, upload and so on), tracked like deliverables:
each one is done when a tool call whose name carries its verb succeeds, and the ones still open are named before
the model finishes. Only a task with MCP servers has any."""

import re
import sys
import weakref
from dataclasses import dataclass
from typing import Any

import taskbridge
from ple import trace
from ple.switches import enabled

MAX_ACTIONS = 8
MAX_TEXT = 160
# each action verb, and the words of a tool name that do it
SYNONYMS: dict[str, tuple[str, ...]] = {
    "send": ("send", "mail", "email", "message", "post", "reply", "forward"),
    "post": ("post", "message", "send", "publish", "create", "add", "comment"),
    "reply": ("reply", "respond", "answer", "comment", "message", "send", "post"),
    "upload": ("upload", "put", "write", "save", "create", "add", "push", "copy", "commit", "import"),
    "share": ("share", "permission", "permissions", "invite", "grant"),
    "create": ("create", "add", "new", "make", "insert", "post", "schedule", "book", "open"),
    "update": (
        "update",
        "edit",
        "set",
        "modify",
        "patch",
        "change",
        "put",
        "insert",
        "append",
        "upsert",
        "write",
        "replace",
    ),
    "add": ("add", "create", "insert", "append", "new", "post", "upload", "put", "save"),
    "open": ("open", "create", "add", "new", "insert"),  # a work package, ticket or issue
    "comment": ("comment", "reply", "note", "annotate", "message", "post"),
    "move": ("move", "transfer", "rename", "transition"),
    "rename": ("rename", "move"),
    "delete": ("delete", "remove", "trash", "archive"),
}
# words of a tool name that only read: a tool whose name has one and no writing verb does no action
READ_WORDS = frozenset(
    (
        "get", "read", "list", "search", "fetch", "find", "view", "history", "draft", "drafts", "query", "download",
        "lookup", "describe", "show", "count", "preview", "info", "status", "whoami", "ping",
    )
)  # fmt: skip
# verbs of a tool name that write (find_and_replace writes; mail_list_emails only reads)
WRITE_VERBS = frozenset(
    (
        "send", "post", "reply", "upload", "share", "create", "update", "comment", "move", "rename", "delete", "add",
        "open", "forward", "publish", "respond", "answer", "put", "write", "save", "push", "copy", "commit",
        "import", "invite", "grant", "make", "insert", "schedule", "book", "edit", "set", "modify", "patch",
        "change", "append", "upsert", "replace", "annotate", "transfer", "transition", "remove", "trash", "archive",
    )
)  # fmt: skip
# what a tool's or an action's words say it is about, to tell a channel post from an email
KINDS = {
    "chat": frozenset(("post", "message", "messages", "chat", "channel", "channels", "thread", "threads", "slack")),
    "mail": frozenset(("mail", "email", "emails", "inbox", "mailbox", "outlook", "gmail")),
    "files": frozenset(("file", "files", "folder", "folders", "upload", "webdav", "drive", "document", "documents")),
    "tasks": frozenset(
        ("issue", "issues", "ticket", "tickets", "card", "cards", "board", "jira", "trello", "openproject", "package")
    ),
    "wiki": frozenset(("wiki", "page", "pages", "confluence")),
    "calendar": frozenset(("calendar", "event", "events", "meeting", "meetings")),
}
# verbs a command opens with; a sentence that opens otherwise is prose, not a step
IMPERATIVE = frozenset(SYNONYMS) | frozenset(
    (
        "read", "write", "prepare", "review", "check", "calculate", "compute", "size", "produce", "draft", "compile",
        "list", "find", "open", "use", "save", "export", "attach", "notify", "include", "summarize", "summarise",
        "provide", "add", "make", "complete", "fill", "mark", "assign", "schedule", "determine", "design", "select",
        "choose", "identify", "verify", "confirm", "estimate", "analyze", "analyse", "evaluate", "document",
        "record", "report", "respond", "answer", "collect", "gather", "compare", "plan", "build", "generate", "give",
        "ensure", "work", "look", "go", "get", "fetch", "download", "set",
    )
)  # fmt: skip
OPENERS = frozenset(("please", "then", "also", "finally", "next", "and", "lastly", "now"))
_VERB = "|".join(SYNONYMS)
_CLAUSE = re.compile(rf"(?i)(?:,\s*|\s)(?:and\s+then|then|and|also)\s+({_VERB})\b")
_NEGATED = re.compile(r"(?i)\b(?:not|never|don't|do\s+not|without|nothing|none|no)\b")
_CONDITION = re.compile(r"(?i)\b(?:if|unless|when|whenever|once|in\s+case)\b")
_NOTHING_AFTER = re.compile(r"(?i)^\s*(?::|(?:nothing|no|none|anything)\b)")
# "open" is an action only for what an app opens: a work package, a ticket, an issue (not "open the drawings")
_OPENED = re.compile(
    r"(?i)^\s+(?:a |an |one |the |\d+ )?(?:new )?(?:work packages?|tickets?|issues?|cards?|cases?|tasks?|pages?)\b"
)
# apps and places that are an app's whatever words stand around them
_APP = re.compile(
    r"(?i)\b(?:nextcloud|slack|jira|confluence|sharepoint|gitlab|github|trello|mattermost|zulip|discord|notion"
    r"|asana|outlook|gmail|openproject|e-?mail(?:s|ed)?|inbox|mailbox|wiki)\b|#[A-Za-z][\w-]*"
)
_TEAMS = re.compile(r"\bTeams\b")  # the app, written with its capital; "design teams" is not it
# places that are an app's only with a name before them (the Reports folder), not as engineering words
_NAMED_PLACE = re.compile(
    r"(?:\b[A-Z][\w&.-]*|[\"“'`][^\"”'`]+[\"”'`])\s+(?:folders?|channels?|threads?|boards?|tickets?|issues?"
    r"|cards?|drive|repo(?:sitory)?|chat|calendar|space|workspace)\b"
)
_LOCAL_PATH = re.compile(r"(?:^|\s)/[\w.-]+|`[^`]*\.[A-Za-z0-9]{1,5}`")
_MARKER = re.compile(r"^\s*(?:[-*•]|\d+[.)])\s+")
_SENTENCE = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9#`\"'])")


@dataclass
class Action:
    verb: str
    text: str  # the instruction's sentence, clipped
    done_by: str = ""  # the tool whose call did it


def _sentences(instruction: str):
    for line in instruction.splitlines():
        line = _MARKER.sub("", line).strip()
        if line:
            yield from (s.strip() for s in _SENTENCE.split(line) if s.strip())


def _first_words(sentence: str) -> tuple[int, str]:
    """Where the sentence's command starts, past an opener such as "Then", and its first word in lower case."""
    pos = 0
    for m in re.finditer(r"[A-Za-z']+", sentence):
        word = m.group(0).lower()
        if word in OPENERS and pos == m.start():
            pos = m.end() + (len(sentence[m.end() :]) - len(sentence[m.end() :].lstrip(" ,")))
            continue
        return m.start(), word
    return pos, ""


def _step(sentence: str) -> tuple[str, int] | None:
    """The action verb of a sentence that asks for one, and where it starts: the verb that opens a command, or
    one after "and" or "then" in a sentence that opens as a command."""
    start, first = _first_words(sentence)
    if first not in IMPERATIVE:
        return None
    if first in SYNONYMS:
        return first, start
    clause = _CLAUSE.search(sentence, start)
    return (clause.group(1).lower(), clause.start(1)) if clause else None


def read(instruction: str) -> list[Action]:
    """The instruction's steps that ask for an app action in a named app or place, at most MAX_ACTIONS. Prose,
    negated and conditional steps, and steps whose only place is a local path, are left out."""
    found = []
    for sentence in _sentences(instruction or ""):
        step = _step(sentence)
        if step is None:
            continue
        verb, at = step
        before, clause = sentence[:at], sentence[at:]
        after = clause[len(verb) :]
        if _NEGATED.search(before) or _CONDITION.search(before) or _NOTHING_AFTER.match(after):
            continue
        if verb == "open" and not _OPENED.match(after):
            continue
        app = _APP.search(clause) or _TEAMS.search(clause)
        if app is None and (_NAMED_PLACE.search(clause) is None or _LOCAL_PATH.search(clause)):
            continue
        text = clause if len(clause) <= MAX_TEXT else clause[: MAX_TEXT - 1] + "…"
        found.append(Action(verb, text[0].upper() + text[1:]))
        if len(found) >= MAX_ACTIONS:
            break
    return found


def _words(text: str) -> set[str]:
    return set(re.findall(r"[a-z]+", re.sub(r"([a-z])([A-Z])", r"\1 \2", text).lower()))


def _kinds(words: set[str]) -> set[str]:
    return {kind for kind, said in KINDS.items() if words & said}


def mark(actions: list[Action], tool, ok: bool) -> Action | None:
    """Marks the open action a successful call did, and returns it: one whose own verb is in the tool's name,
    else one whose verb a word of the name does, preferring the one about the same kind of place (a channel or
    an email). A tool that only reads (a reading word and no writing verb in its name, or marked read-only)
    does none."""
    if not ok:
        return None
    name = str(tool.get("name", "") if isinstance(tool, dict) else tool).rsplit("__", 1)[-1]
    annotations = tool.get("annotations") if isinstance(tool, dict) else None
    if isinstance(annotations, dict) and annotations.get("readOnlyHint") is True:
        return None
    words = _words(name)
    if not words or (words & READ_WORDS and not words & WRITE_VERBS):
        return None
    open_actions = [a for a in actions if not a.done_by]
    kinds = _kinds(words)
    for fits in (lambda a: a.verb in words, lambda a: bool(words & set(SYNONYMS[a.verb]))):
        if hits := [a for a in open_actions if fits(a)]:
            best = max(hits, key=lambda a: len(kinds & _kinds(_words(a.text))))
            best.done_by = name
            return best
    return None


_states: "weakref.WeakKeyDictionary[Any, list[Action]]" = weakref.WeakKeyDictionary()


def _actions(session) -> list[Action]:
    if not enabled("actions") or not getattr(session, "mcp_servers", None):
        return []
    if session not in _states:
        found = _states[session] = read(getattr(session, "instruction", "") or "")
        trace.note(session, "actions", f"{len(found)} read")
        trace.items(session, "action", [a.text for a in found])
    return _states[session]


def called(session, tool, answer: str) -> None:
    """Notes an app tool's call (its descriptor, or its name); one that answered without an error does the open
    action it fits."""
    try:
        if done := mark(_actions(session), tool, not str(answer).startswith("error")):
            trace.note(session, "action-done", f"{done.verb} by {done.done_by}")
    except taskbridge.Cancelled:
        raise
    except Exception as exc:  # noqa: BLE001 - tracking must never cost the call
        print(f"ple: action tracking skipped: {type(exc).__name__}: {exc}", file=sys.stderr, flush=True)


def done(session) -> list[str]:
    """The actions a successful call has done, as clauses."""
    try:
        return [_clause(a.text) for a in _actions(session) if a.done_by]
    except Exception:  # noqa: BLE001 - tracking must never cost the trial
        return []


def listed(session) -> list[Action]:
    """Every action the instruction asks for, done or not."""
    try:
        return list(_actions(session))
    except Exception:  # noqa: BLE001 - tracking must never cost the trial
        return []


def pending(session) -> list[Action]:
    """The actions no successful call has done yet."""
    try:
        return [a for a in _actions(session) if not a.done_by]
    except Exception:  # noqa: BLE001 - tracking must never cost the trial
        return []


def _clause(text: str) -> str:
    text = text.rstrip(" .;:!")
    return text[0].lower() + text[1:] if len(text) > 1 and not text[1].isupper() else text


def note(session) -> str:
    """One line per open action, for the check before the model finishes; empty when none is open."""
    return "\n".join(
        f"The instruction asks you to {_clause(a.text)}; no tool call that does this has succeeded yet."
        for a in pending(session)
    )
