"""The decision ledger: each engineering decision with its evidence, the alternatives it rejected and the
requirements and calculations it feeds, so a failing check points back to what to revisit."""

from dataclasses import dataclass

MAX_TEXT = 300


@dataclass
class Decision:
    id: str
    question: str
    choice: str
    why: str = ""
    rejected: tuple[str, ...] = ()
    sources: tuple[str, ...] = ()
    feeds: tuple[str, ...] = ()  # requirement and calculation ids
    by: str = "model"  # "precedence": settled by the order of precedence; "open": a conflict left to the model
    between: tuple[str, ...] = ()  # the two requirements of a conflict this decision settles


def _text(value) -> str:
    return "" if value is None else " ".join(str(value).split())[:MAX_TEXT]


def _list(value, split: bool = False) -> tuple[str, ...]:
    """A tool argument as a tuple of strings: a list, or one string (split on commas when `split`)."""
    if value is None:
        return ()
    items = value if isinstance(value, list | tuple) else [value]
    out = []
    for item in items:
        text = _text(item)
        out += [p.strip() for p in text.split(",")] if split else [text]
    return tuple(x for x in out if x)


class Decisions:
    """One trial's decisions, in the order they were first made."""

    def __init__(self) -> None:
        self._items: dict[str, Decision] = {}
        self.last: Decision | None = None  # the decision the last successful `decide` made or updated

    def get(self, did) -> Decision | None:
        key = _text(did).lower()
        return next((d for d in self._items.values() if d.id.lower() == key), None) if key else None

    def items(self) -> list[Decision]:
        return list(self._items.values())

    def _next_id(self) -> str:
        return f"D{len(self._items) + 1}"

    def decide(self, args: dict) -> str:
        """Records or updates one decision (by id, or by the same question); returns the reply for the model."""
        question, choice = _text(args.get("question")), _text(args.get("choice"))
        if not question:
            return "error: question is required"
        if not choice:
            return "error: choice is required"
        given = _text(args.get("id"))
        same = next((d for d in self._items.values() if d.question.lower() == question.lower()), None)
        existing = self.get(given) if given else same
        kept = existing or Decision("", "", "")
        made = Decision(
            existing.id if existing else (given or self._next_id()),
            question,
            choice,
            _text(args.get("why")),
            _list(args.get("rejected")),
            _list(args.get("sources")) or kept.sources,
            _list(args.get("feeds"), split=True) or kept.feeds,
            between=kept.between,
        )
        self._items[made.id] = made
        self.last = made
        feeds = f" Feeds {', '.join(made.feeds)}." if made.feeds else ""
        return f"{'Updated' if existing else 'Recorded'} {made.id}: {question} {choice}.{feeds}"

    def add_precedence(self, winner: str, loser: str, reason: str, sources: tuple[str, ...]) -> Decision:
        """Records that requirement `winner` governs over `loser` by the order of precedence."""
        made = Decision(
            self._next_id(),
            f"Which of {winner} and {loser} governs?",
            winner,
            reason,
            (loser,),
            tuple(sources),
            (winner, loser),
            by="precedence",
            between=(winner, loser),
        )
        self._items[made.id] = made
        return made

    def add_open(self, a: str, b: str, reason: str, sources: tuple[str, ...]) -> Decision:
        """Records that requirements `a` and `b` disagree and no order of precedence settles which governs."""
        made = Decision(
            self._next_id(),
            f"Which of {a} and {b} governs?",
            "not settled",
            reason,
            (),
            tuple(sources),
            (a, b),
            by="open",
            between=(a, b),
        )
        self._items[made.id] = made
        return made

    def feeding(self, rid: str) -> list[Decision]:
        """The decisions that feed requirement or calculation `rid`."""
        key = rid.strip().lower()
        return [d for d in self._items.values() if key in (f.lower() for f in d.feeds)]

    def block(self, max_lines: int = 12) -> str:
        """The decisions for the final message; empty when there are none."""
        lines = []
        for d in self.items()[:max_lines]:
            notes = [d.why] if d.why else []
            if d.by == "precedence":
                notes.append("by the order of precedence")
            elif d.rejected:
                notes.append(f"rejected: {', '.join(d.rejected)}")
            lines.append(f"- {d.id} {d.question} {d.choice}" + (f" ({'; '.join(notes)})" if notes else ""))
        if len(self._items) > max_lines:
            lines.append(f"- and {len(self._items) - max_lines} more")
        return "Decisions:\n" + "\n".join(lines) if lines else ""
