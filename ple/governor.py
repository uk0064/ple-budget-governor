"""The states a task moves through and the share of its budget each one gets. No I/O: callers say how much of
the budget is used and when the deliverables change, and this says which state is due, when a first version is
late, when the deliverables have stood still too long, and whether the task may still be sent back."""

import math
from dataclasses import dataclass, field

from ple.profiles import EFFORT_ORDER
from ple.switches import enabled

STATES = ("intake", "documents", "basis", "compute", "check", "qa", "issue")
SHARES = {"intake": 0.05, "documents": 0.05, "basis": 0.10, "compute": 0.50, "check": 0.10, "qa": 0.05, "issue": 0.10}
STOP_AT = 0.95  # the rest is held for the summary
FIRST_VERSION_BY = 0.25
REMIND_EVERY = 0.05
MAX_REMINDERS = 4
MAX_RETURNS_PER_STATE = 3
MAX_RETURNS_PER_TASK = 8
MAX_EARLY_RETURNS = 12  # answers sent back before a first version is due; these are not counted as returns
# the reasoning effort each state's work calls for: reading at medium, the basis, the numbers and their checks
# at high, the last passes at medium and the issue at low
EFFORT = {
    "intake": "medium",
    "documents": "medium",
    "basis": "high",
    "compute": "high",
    "check": "high",
    "qa": "medium",
    "issue": "low",
}
RETURN_MIN_SHARE = 0.05  # a return needs this much of the budget left before the issue share starts
STANDSTILL_AFTER = 0.15  # deliverables unchanged for this share of the budget have stood still
NOTE_EVERY = 0.10  # the wait between two notes about the same standstill
MAX_STANDSTILL_NOTES = 3

_FLOAT_SLACK = 1e-9


def ends() -> dict[str, float]:
    """The share of the budget at which each state ends."""
    total, found = 0.0, {}
    for state in STATES:
        total += SHARES[state]
        found[state] = round(total, 6)
    return found


def due(used: float) -> str:
    """The state the budget calls for. Intake costs no model calls, so the answer is never earlier than documents."""
    for state, end in ends().items():
        if state != "intake" and end > used + _FLOAT_SLACK:
            return state
    return STATES[-1]


def used(spent: float | None, limit: float | None, elapsed: float | None, total: float | None) -> float | None:
    """The share of the budget used: the larger of the spend share and the time share, or None when neither is known."""
    shares = [
        max(0.0, part / whole)
        for part, whole in ((spent, limit), (elapsed, total))
        if part is not None and whole is not None and whole > 0
    ]
    return max(shares) if shares else None


def effort_for(state: str, levels: dict[str, str], default: str, wanted: str | None = None) -> str | None:
    """The reasoning effort `state` calls for, or `wanted` when given; None, to keep `default` (the level the
    model is set to), when the profile does not mark that level ok or it is above `default`. A profile with no
    level measured sends the levels its provider documents."""
    wanted = wanted or EFFORT.get(state)
    measured = any(v == "ok" or v.startswith("rejected") for v in levels.values())
    usable = ("ok", "documented") if enabled("doclevels") and not measured else ("ok",)
    if wanted is None or levels.get(wanted) not in usable or default not in EFFORT_ORDER:
        return None
    return wanted if EFFORT_ORDER.index(wanted) <= EFFORT_ORDER.index(default) else None


def plateau(sense: str, values: list[float], passes: int = 3, below: float = 0.01) -> bool:
    """Whether each of the last `passes` values improved on the best before it by less than `below` of that best,
    in the objective's sense ("min" or "max"), a worse value counting as no gain; False until there are that many
    passes after a first value. A best of zero is scaled by the new value."""
    if len(values) <= passes:
        return False
    pick = min if sense == "min" else max
    best = pick(values[:-passes])
    for new in values[-passes:]:
        gain = best - new if sense == "min" else new - best
        scale = abs(best) or abs(new)
        if gain > 0 if not scale else gain / scale >= below:
            return False
        best = pick(best, new)
    return True


def percent(share: float) -> int:
    """A share as a whole percentage, rounded down."""
    return math.floor(share * 100 + 1e-6)


@dataclass
class Governor:
    state: str = "documents"
    returns: dict[str, int] = field(default_factory=dict)
    reminders: int = 0
    floor: str | None = None  # the state that was due when the task was last sent back
    changed_at: float | None = None  # the share of the budget used when the deliverables last changed
    standstill_notes: int = 0
    noted_at: float | None = None  # the share of the budget used when the last standstill note was sent
    compute_at: float | None = None  # the share of the budget used when the work was last taken up
    early: int = 0  # answers sent back before a first version was due
    delay: float = 0.0  # the share by which a return to basis put the first version off

    def catch_up(self, used: float) -> str | None:
        """Moves to the state the budget calls for when that is later than the current one, and returns it.

        After a return the budget moves the task on only to a state later than the one that was due when the
        return was granted: the share that allowed the return must not undo it on the next call."""
        target = due(used)
        if self.floor is not None and STATES.index(target) <= STATES.index(self.floor):
            return None
        if not self.advance(target):
            return None
        if target == "compute":
            self.compute_at = used
        return target

    def advance(self, to: str) -> bool:
        """Moves forward to `to`; False when `to` is not later than the current state."""
        if STATES.index(to) <= STATES.index(self.state):
            return False
        self.state, self.floor = to, None
        return True

    def back(self, to: str, used: float, need: float = RETURN_MIN_SHARE) -> bool:
        """Sends the task into `to` as a return, if the caps and the budget still allow one: `need` is the share
        of the budget the return must leave before the issue share starts."""
        if self.returns.get(to, 0) >= MAX_RETURNS_PER_STATE or sum(self.returns.values()) >= MAX_RETURNS_PER_TASK:
            return False
        if used + need > ends()["qa"] + _FLOAT_SLACK:
            return False
        self.returns[to] = self.returns.get(to, 0) + 1
        self.state, self.floor = to, due(used)
        if to == "compute":
            self.compute_at = used
        return True

    def back_early(self, used: float) -> bool:
        """Sends an answer that came with nothing delivered back to compute without counting a return, while a
        first version is not yet due. The budget bounds these, and a count does where no budget is measured."""
        if used + _FLOAT_SLACK >= FIRST_VERSION_BY + self.delay or self.early >= MAX_EARLY_RETURNS:
            return False
        self.early += 1
        self.state, self.floor, self.compute_at = "compute", due(used), used
        return True

    def reminder_due(self, used: float) -> bool:
        """Whether to remind about a missing first version now; each True counts one reminder."""
        if self.reminders >= MAX_REMINDERS:
            return False
        if used + _FLOAT_SLACK < FIRST_VERSION_BY + self.delay + REMIND_EVERY * self.reminders:
            return False
        self.reminders += 1
        return True

    def seen_change(self, used: float) -> None:
        """Records that the deliverables changed, or first existed, with `used` of the budget spent."""
        self.changed_at = used

    def stood_still(self, used: float) -> bool:
        """Whether a first version exists and the deliverables have stood still since."""
        return self.changed_at is not None and used + _FLOAT_SLACK >= self.changed_at + STANDSTILL_AFTER

    def standstill_due(self, used: float) -> bool:
        """Whether to say now that the deliverables have stood still; each True counts one note.

        Only while the work is being done: the later states say it in their own briefs. A note waits
        STANDSTILL_AFTER from the last change, or from when the work was last taken up if that is later (the
        stages before it are for reading, and a return comes with its own instruction); then NOTE_EVERY from
        the last note while nothing changes."""
        if self.changed_at is None or self.state != "compute" or self.standstill_notes >= MAX_STANDSTILL_NOTES:
            return False
        since = max(self.changed_at, self.compute_at or 0.0)
        noted = self.noted_at is not None and self.noted_at + _FLOAT_SLACK >= since
        wait_until = self.noted_at + NOTE_EVERY if noted else since + STANDSTILL_AFTER
        if used + _FLOAT_SLACK < wait_until:
            return False
        self.standstill_notes += 1
        self.noted_at = used
        return True
