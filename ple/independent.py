"""The independent check: the message that opens a second conversation on work the first one finished.

The conversation that wrote a deliverable has settled its conclusions and reads its own files as complete.
Engineering work is checked by someone who did not do it, so a new conversation gets the task, the deliverables
as they stand and the project's files, and none of the reasoning behind them. It has the same tools, corrects
the files itself and writes the final summary. This module only writes its messages; the loop and the budget
are the orchestrator's.
"""

import posixpath
from collections.abc import Collection, Sequence

from ple import registers
from ple.audit import AuditLine, problems
from ple.registers import Register
from ple.safekeep import Put

TEXT_CHARS = 40_000  # for the memos' text together
REGISTER_CHARS = 20_000  # for the registers' rows together
SUMMARY_CHARS = 20_000  # the check's answer replaces the summary, so it reads all of it
MAX_CITED = 30
MEMO_FORMATS = (".md", ".docx", ".pdf", ".txt", ".html")
LAID_OUT = (".docx", ".pdf")
TEXT_ONLY = "reads, as text only (open the file for its layout, headers and pictures)"
CUT = "[cut here: read the file for the rest]"
UNSHOWN = "read the file"

DONE = (
    "The work above is done. Another engineer did it, and you are its independent checker: you have not seen how"
    " they worked. Take nothing in it as settled. The project's files decide, and you correct the deliverables"
    " yourself, at their paths."
)
STOPPED = (
    "Another engineer worked on this and was stopped before the end. You are their independent checker, and you"
    " finish what they left undone: you have not seen how they worked. Take nothing in it as settled. The project's"
    " files decide, and you correct and complete the deliverables yourself, at their paths."
)
APPS_DONE = (
    "What was already done in the project's apps stands: do not repeat it, but replace a file you corrected there too."
)
APPS_STOPPED = (
    "They may not have got to what the task asks for in the project's apps. Look there before you act: do what is"
    " missing once the files are right, do not repeat what is done, and replace a file you corrected there too."
)
ON_RECORD = " Done in the apps so far, as far as the record shows: {done}."

OPENING = """{task}

---

{stands}

The deliverables as they stand:
{deliverables}

{summary}
{found}{registers}
How to check:
1. Take each conclusion, quantity and recommendation in turn. Open the project file it rests on and settle four \
things.
   - Does the rule or limit apply to this item as it is: its type, size, place, date and condition? Read the \
rule's own scope, thresholds and exceptions. The deliverable says which rule governs and why it applies.
   - Is everything the conclusion needs on file: the test, the approval, the signature, the current revision, \
the input value? If something is missing, the deliverable names it and who has to supply it, and does not assume it.
   - Do the files agree? Where two differ, the deliverable names both and says which governs and why.
   - What follows? The deliverable says what the finding stops, changes or releases, until what is done, and by whom.
2. Recalculate each result that a conclusion depends on.
3. Go through the task ask by ask, and the project's files one by one, for what the deliverables leave out.
4. Take out, or mark as an assumption, each statement that nothing supports: no project file, no published \
standard it names, and no calculation shown. Do the same with each condition that the governing rule does not set.

Correct each point in the file as soon as you have settled it; do not save the corrections for the end. Change \
only what the task, a project file or a published standard bears out. Keep everything else as it is, and keep to the length and format \
the task sets.{apps}

{budget}When the deliverables are right, answer without calling a tool: the final summary of the whole work, as \
the task asks for it, with what was delivered, where, and the results that matter. It replaces the summary above, \
so write it about the work and not about this check."""

REGISTER = """

A requirement the work meets but the register leaves out reads as one that nobody considered.
- Go through the project's files, one by one. For each that no row cites, open it and add a row for every \
requirement in it that governs this work.
- Then add what is passed over most easily: requirements the work meets without effort; limits set in vendor \
data, permits and letters; what the drawings, schedules and calculations themselves must show; the basis of cost \
and of dates.
- One requirement to a row, with the document and clause as printed there, the limit with its units, and where the \
work meets it. No row for a superseded document or a requirement that does not apply.
- Then build again any package that holds the register, with the script that made it if there is one, and keep \
every other file in it as it is. Open it to see that the rows are in it.
"""

WRAP_UP = (
    "{used}% of the budget for this check is used. Put the corrections you have settled into the files now, open each"
    " file you changed once more, and then answer with the final summary of the whole work."
)
SHORT = 0.5  # an answer under this part of the summary's length is a remark about the check, not a new summary
WHOLE_CHARS = 3_000  # an answer this long is a summary however long the first one was
ASK_WHOLE = (
    "Your answer takes the place of the engineer's final summary, and it says much less. Answer again with the final"
    " summary of the whole work, as the task asks for it: what was delivered, where, and the results that matter,"
    " with your corrections in it."
)
ASK_AGAIN = "Give the whole summary again then: the last answer you give is the one that is kept."
CLOSING = (
    " Your answer takes the place of the engineer's final summary, so give the whole of it again, as the task asks"
    " for it, with your corrections in it. What you did not change stays as theirs says."
)
NOT_DONE = " Say too what the task asks for that is not done yet."
WAS_PUT_BACK = (
    " What you left unfinished was put back as it stood before your check: {files}. Describe it as it was then."
)
WAS_LOST = " These are missing or broken, and their earlier versions could not be put back: {files}. Say so."
AFTER = "After an independent check: {answer}"
CHANGED = "Corrected after this summary was written: {files}."
SHRUNK = (
    "{path} holds {now:,} bytes; before your check it held {before:,}. If you did not mean to take that much out,"
    " write it whole again, with your corrections in it: the earlier version is at {copy}."
)
MAX_ASKED = 10  # files asked about one by one
MORE_SHRUNK = "{count} more files hold under half of what they did: compare them with the copies in {folder}."
PUT_BACK = (
    "\n\nThe independent check left these files worse than it found them, and the versions from before it were put"
    " back: {files}."
)
LOST = (
    "\n\nThe independent check left these files missing or broken, and the versions from before it could not be put"
    " back: {files}."
)
MAX_TOLD = 10  # files that went back named one by one


def stands(answer: str, summary: str) -> bool:
    """Whether the check's `answer` can take the place of the whole `summary`, or is only a remark."""
    answer = answer.strip()
    return bool(answer) and len(answer) >= min(SHORT * len(summary.strip()), WHOLE_CHARS)


def final_message(summary: str, answer: str, changed: list[str]) -> str:
    """The trial's final message after the check: its `answer` when that stands for the whole work; else the last
    whole `summary`, and with it the answer as a remark or, without one, the files `changed` since."""
    summary, answer = summary.strip(), answer.strip()
    if stands(answer, summary) or not summary:
        return answer
    more = AFTER.format(answer=answer) if answer else CHANGED.format(files=", ".join(changed)) if changed else ""
    return f"{summary}\n\n{more}" if more else summary


def _names(puts: list[Put], reasons: bool = False) -> str:
    named = [put for put in puts if put.count == 1][:MAX_TOLD]
    more = sum(put.count for put in puts) - len(named)
    told = [posixpath.basename(put.path.rstrip("/")) + (f" ({put.why})" if reasons else "") for put in named]
    return ", ".join(told) + (f" and {more} more" if more else "")


def closing(back: Collection[Put]) -> str:
    """What to add to the request for the final summary when the budget ends the check: that the answer takes the
    place of the first summary, and which files went `back` to how they stood before the check or could not."""
    done, lost = [put for put in back if put.done], [put for put in back if not put.done]
    text = CLOSING + (WAS_PUT_BACK.format(files=_names(done, True)) if done else "")
    return text + (WAS_LOST.format(files=_names(lost, True)) if lost else "")


def after_the_check(back: Collection[Put], its_own: bool) -> str:
    """What the final message says of the files that went `back`, or could not. When the message is not the
    check's own (`its_own`), it was written before the check, and describes the ones that did as they are again."""
    done, lost = [put for put in back if put.done and its_own], [put for put in back if not put.done]
    text = PUT_BACK.format(files=_names(done)) if done else ""
    return text + (LOST.format(files=_names(lost)) if lost else "")


def _sizes(stamps: dict | None, kept: dict[str, str]) -> dict[str, tuple[int, str]]:
    """How much each file holds by the deliverables' `stamps`, the files of a folder too, and where its copy is."""
    found = {}
    for path, (kind, held, *_) in (stamps or {}).items():
        if path not in kept:
            continue
        if kind == "file":
            found[path] = (held, kept[path])
            continue
        for line in held:
            size, _, name = line.split(" ", 2)
            found.setdefault(name, (int(size), kept[path] + name[len(path.rstrip("/")) :]))
    return found


def shrunk(began: dict | None, now: dict | None, kept: dict[str, str]) -> str:
    """A question about each file that holds under half of what it did when the check `began`, by the stamps of
    the deliverables then and `now`: a correction written alone, in place of the corrected file, looks like that."""
    before, asked = _sizes(began, kept), []
    for path, (size, copy) in sorted(_sizes(now, kept).items()):
        if path in before and size < SHORT * before[path][0]:
            asked.append(SHRUNK.format(path=path, now=size, before=before[path][0], copy=copy))
    if len(asked) > MAX_ASKED:
        folder = posixpath.dirname(next(iter(kept.values())))
        asked[MAX_ASKED:] = [MORE_SHRUNK.format(count=len(asked) - MAX_ASKED, folder=folder)]
    return "\n".join(asked)


def _clipped(text: str, most: int, mark: str = CUT) -> str:
    return text if len(text) <= most else f"{text[:most]}\n{mark}"


def _line(line: AuditLine) -> str:
    if line.state == "missing":
        return f"- {line.path}: not written yet. Write it first, complete."
    return f"- {line.path}: {line.detail or line.state}"


def _memos(texts: dict[str, str]) -> list[str]:
    parts, left = [], TEXT_CHARS
    for path, text in texts.items():
        if not path.lower().endswith(MEMO_FORMATS):
            continue
        shown = TEXT_ONLY if path.lower().endswith(LAID_OUT) else "reads"
        parts.append(f"{path} {shown}:\n{_clipped(text.strip(), left)}" if left > 0 else f"{path}: {UNSHOWN}")
        left -= len(text)
    return parts


def _register(register: Register, room: int) -> str:
    if not register.rows:
        return f"{register.name} is a register of requirements. It has a header and no rows."
    named = [f"{name} ({count})" for name, count in register.cited]
    more = f" and {len(named) - MAX_CITED} more" if len(named) > MAX_CITED else ""
    sources = f", from {', '.join(named[:MAX_CITED])}{more}" if named else ""
    rows = "\n".join(" | ".join(cell.strip() for cell in row) for row in (register.header, *register.rows))
    return (
        f"{register.name} is a register of requirements. It has {len(register.rows)} rows{sources}."
        f"\n{_clipped(rows, max(room, 0))}"
    )


def found_registers(lines: list[AuditLine]) -> list[Register]:
    """The registers of requirements among the deliverables the audit `lines` read back."""
    return registers.find({path: content for line in lines for path, content in (line.content or {}).items()})


def _registers(lines: list[AuditLine]) -> str:
    parts, left = [], REGISTER_CHARS
    for register in found_registers(lines):
        parts.append(_register(register, left))
        left -= len(parts[-1])
    return "\n" + "\n\n".join(parts) + REGISTER if parts else ""


def opening(
    task: str,
    lines: list[AuditLine],
    texts: dict[str, str],
    summary: str,
    budget: str,
    *,
    stopped: bool = False,
    has_apps: bool = True,
    done: Sequence[str] = (),
    open_actions: str = "",
) -> str:
    """The message a second conversation starts from: the `task` as the first one got it, the deliverables as the
    audit `lines` found them, the memos' `texts` by path, the first one's `summary`, and what it may spend.
    `stopped` is whether the first one ran out of its budget, `has_apps` whether the task offers apps beside its
    files; `done` and `open_actions` are what is on record of the app actions it asks for, when that is kept."""
    found = problems(lines)
    summary = summary.strip()
    apps = ""
    if has_apps:
        apps = " " + (APPS_STOPPED if stopped else APPS_DONE)
        apps += ON_RECORD.format(done="; ".join(done)) if done else ""
        apps += f"\n{open_actions}" if open_actions else ""
    return OPENING.format(
        task=task,
        stands=STOPPED if stopped else DONE,
        apps=apps,
        deliverables="\n\n".join(["\n".join(_line(line) for line in lines), *_memos(texts)]),
        summary=f"The engineer's final summary:\n{_clipped(summary, SUMMARY_CHARS, '[cut here]')}"
        if summary
        else "The engineer gave no final summary.",
        found="\nAn automatic look at the files found:\n" + "".join(f"- {p}\n" for p in found) if found else "",
        registers=_registers(lines),
        budget=f"You have {budget}. " if budget else "",
    )
