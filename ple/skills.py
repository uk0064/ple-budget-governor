"""Procedure cards: short methods for common task families, chosen by the task's own words and the types of its
files, and added to the first message. A card's first line lists its signal words and file types; the rest is the
card as the model reads it."""

import re
import sys
from dataclasses import dataclass
from pathlib import Path

import taskbridge
from ple import guard
from ple.switches import enabled

CARDS = Path(__file__).resolve().parent.parent / "skills"
THRESHOLD = 3  # signal words, plus one when the task's files include a type the card names
HEADER = "\n\nMethods that fit this task:\n\n"
_FIRST = re.compile(r"signals:(?P<signals>[^;]*);\s*files:(?P<files>.*)")


@dataclass(frozen=True)
class Card:
    name: str
    title: str
    signals: tuple[str, ...]
    files: tuple[str, ...]
    text: str  # the card without its signal line


def _items(text: str) -> tuple[str, ...]:
    return tuple(dict.fromkeys(item.strip().lower() for item in text.split(",") if item.strip()))


def _card(path: Path) -> Card | None:
    first, _, rest = path.read_text(encoding="utf-8").partition("\n")
    found, text = _FIRST.fullmatch(first.strip()), rest.strip()
    if found is None or not text.startswith("# "):
        return None
    return Card(path.stem, text.splitlines()[0][2:].strip(), _items(found["signals"]), _items(found["files"]), text)


def load(folder: Path = CARDS) -> list[Card]:
    """The cards in `folder`, by name; a file that is not a card is left out."""
    cards = []
    for path in sorted(folder.glob("*.md")):
        try:
            card = _card(path)
        except (OSError, UnicodeDecodeError):
            card = None
        if card is not None:
            cards.append(card)
    return cards


def _said(signal: str, text: str) -> bool:
    words = r"[\s-]+".join(re.escape(word) for word in signal.split())
    return re.search(rf"(?<!\w){words}(?:s|es)?(?!\w)", text) is not None


def _words(card: Card, text: str) -> int:
    return sum(_said(s, text) for s in card.signals)


def score(card: Card, instruction: str, files: list[str]) -> int:
    """One per distinct signal the instruction states, and one when any of `files` has a type the card names.
    File types count once: most tasks ship PDFs and workbooks, which say little about the family."""
    types = {Path(f).suffix.lower() for f in files}
    return _words(card, instruction.lower()) + bool(types & set(card.files))


def pick(instruction: str, files: list[str], most: int = 2) -> list[Card]:
    """At most `most` cards scoring at least THRESHOLD, best first, a tie going to the card with more signal
    words; a card after the first only when it scores at least half as much."""
    text = instruction.lower()
    scored = [(score(card, instruction, files), _words(card, text), card) for card in load()]
    kept = sorted((sc for sc in scored if sc[0] >= THRESHOLD), key=lambda sc: (-sc[0], -sc[1], sc[2].name))
    return [card for s, _, card in kept[:most] if 2 * s >= kept[0][0]]


def render(cards: list[Card]) -> str:
    return HEADER + "\n\n".join(card.text for card in cards) if cards else ""


def note(session) -> str:
    """The cards that fit the trial's task, for the first message; empty when none fits."""
    if not enabled("skills") or guard.state_for(session) is None:
        return ""
    try:
        cards = pick(session.instruction or "", guard.task_files(session))
        if cards:
            print(f"ple: skills: {', '.join(card.name for card in cards)}", file=sys.stderr, flush=True)
        return render(cards)
    except taskbridge.Cancelled:
        raise
    except Exception as exc:  # noqa: BLE001 - a card is worth less than the trial
        print(f"ple: skills skipped: {type(exc).__name__}: {exc}", file=sys.stderr, flush=True)
        return ""
