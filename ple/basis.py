"""Requirement sentences in the basis of design ("shall not exceed 2 %"), and which of them neither the recorded
requirements nor the deliverables answer, so a stated limit is not silently left out."""

import math
import re
from dataclasses import dataclass, replace

from ple.units import Quantity, UnitError, parse_quantity, same_as_shown

MAX_SENTENCES = 200
MAX_SENTENCE_CHARS = 400
MAX_DELIVERED_CHARS = 2_000_000
RELATIVE = 1e-6

_TRIGGER = re.compile(
    r"\b(?:shall|must|not (?:to )?exceed|no (?:more|less|greater) than|at least|minimum|maximum|min\.|max\."
    r"|limited to|required|requires)\b",
    re.IGNORECASE,
)
_SPLIT = re.compile(r"(?<=[.;!?])\s+(?=[A-Z0-9(])|\n+")
_AMOUNT = re.compile(
    r"(?<![\w.\-/])(?P<num>\d{1,3}(?:,\d{3})+|\d+)(?P<frac>\.\d+)?\s?"
    r"(?P<unit>(?:sq|cu)\.?\s+[A-Za-z]+|%|°\s?[CF]\b|[A-Za-zµΩ°][\w/·^²³µΩ°\-]*)"
    r"(?P<after>\s+\w+)?"
)
_NUMBER = re.compile(r"(?<![\w.\-/])(\d{1,3}(?:,\d{3})+|\d+)(\.\d+)?(?![\w.]*\d)")
_PROSE_AFTER_IN = {
    "the", "a", "an", "each", "all", "every", "any", "accordance", "order", "addition", "lieu", "which", "this",
    "that", "these", "those", "its", "their", "total", "case", "cases", "place", "front", "series", "parallel",
}  # fmt: skip


@dataclass(frozen=True)
class Amount:
    text: str  # the number without thousands separators, and the unit as written
    quantity: Quantity

    def __str__(self) -> str:
        return self.text


@dataclass(frozen=True)
class Sentence:
    text: str
    quantities: tuple[Amount, ...]
    where: str = ""  # the file and part it came from
    open: tuple[str, ...] = ()  # the amounts nothing answers


def quantities(text: str) -> tuple[Amount, ...]:
    """The amounts with a known unit in `text`, in order."""
    found = []
    for m in _AMOUNT.finditer(text):
        unit = m.group("unit").rstrip(".-")
        if unit == "a" or not unit:
            continue
        if unit == "in" and (m.group("after") or "").strip().lower() in _PROSE_AFTER_IN:
            continue
        number = m.group("num").replace(",", "") + (m.group("frac") or "")
        try:
            q = parse_quantity(f"{number} {unit}")
        except (UnitError, ValueError):
            continue
        found.append(Amount(f"{number} {' '.join(unit.split())}", q))
    return tuple(found)


def requirement_sentences(text: str, where: str = "") -> list[Sentence]:
    """The sentences of `text` that state a requirement with at least one amount, at most MAX_SENTENCES."""
    out = []
    for raw in _SPLIT.split(text):
        sentence = " ".join(raw.split())
        if not sentence or len(sentence) > MAX_SENTENCE_CHARS or not _TRIGGER.search(sentence):
            continue
        if amounts := quantities(sentence):
            out.append(Sentence(sentence, amounts, where))
            if len(out) >= MAX_SENTENCES:
                break
    return out


def _same(a: Quantity, b: Quantity) -> bool:
    return a.dim == b.dim and math.isclose(a.si, b.si, rel_tol=RELATIVE, abs_tol=1e-12)


# a number right after one of these words names a table, a clause or a page rather than stating an amount
_LABEL = re.compile(
    r"(?i)\b(?:table|figure|fig|section|sect|clause|article|chapter|appendix|note|page|sheet|detail|item|no|part"
    r"|step|rev|revision)\.?\s*$"
)
_INCH = r"(?:\"|”|″|in\b\.?|inch(?:es)?\b)"
_FOOT = r"(?:'|’|′|ft\b\.?|feet\b|foot\b)"
_FT_IN = re.compile(
    rf"(?<![\w.])(?P<ft>\d+(?:\.\d+)?)\s*{_FOOT}\s*-?\s*(?P<inch>\d+(?:\.\d+)?(?:\s+\d+/[1-9]\d*)?|\d+/[1-9]\d*)\s*{_INCH}"
)
_FRACTION = re.compile(rf"(?<![\w./])(?:(?P<whole>\d+)[\s-]+)?(?P<n>\d+)/(?P<d>[1-9]\d*)\s*(?P<unit>{_INCH}|{_FOOT})")


def _fraction(text: str) -> float:
    whole, _, frac = text.strip().rpartition(" ")
    if "/" not in frac:
        return float(text)
    n, d = frac.split("/")
    return (float(whole) if whole else 0.0) + int(n) / int(d)


def _imperial(text: str) -> list[tuple[str, str]]:
    """The lengths `text` writes in feet and inches or with a fraction (6'-8", 6 ft 8 in, 1/2 in, 3/4"), each as
    (number, unit) with the number in decimals."""
    found = []
    for m in _FT_IN.finditer(text):
        found.append((f"{12 * float(m.group('ft')) + _fraction(m.group('inch')):g}", "in"))
    for m in _FRACTION.finditer(text):
        value = (int(m.group("whole")) if m.group("whole") else 0) + int(m.group("n")) / int(m.group("d"))
        found.append((f"{value:g}", "in" if re.match(_INCH, m.group("unit")) else "ft"))
    return found


def _plain_numbers(text: str) -> set[float]:
    """The numbers written alone in `text`, less those that name a table, a clause, a note or a page."""
    return {
        float(m.group(1).replace(",", "") + (m.group(2) or ""))
        for m in _NUMBER.finditer(text)
        if not _LABEL.search(text[max(0, m.start() - 12) : m.start()])
    }


def _numbers(text: str) -> set[float]:
    """The plain numbers in `text`, such as a table cell's 120 under a `flow_gpm` header."""
    return {float(m.group(1).replace(",", "") + (m.group(2) or "")) for m in _NUMBER.finditer(text)}


def unanswered(sentences: list[Sentence], recorded: list[str], delivered: str, most: int = 5) -> list[Sentence]:
    """The sentences with an amount that no recorded limit and nothing in the delivered text states, in order, at
    most `most`; each carries those amounts in `open`. An amount is stated by the same quantity in any units, or
    by its own number written alone (a table cell whose header names the unit)."""
    delivered = delivered[:MAX_DELIVERED_CHARS]
    known = [a.quantity for text in recorded for a in quantities(str(text))]
    known += [a.quantity for a in quantities(delivered)]
    numbers = _numbers(delivered) | {n for text in recorded for n in _numbers(str(text))}

    def stated(a: Amount) -> bool:
        return any(_same(a.quantity, k) for k in known) or float(a.text.split()[0]) in numbers

    out = []
    for sentence in sentences:
        left = tuple(a.text for a in sentence.quantities if not stated(a))
        if left:
            out.append(replace(sentence, open=left))
            if len(out) >= most:
                break
    return out


def mentions(text: str, amount: Quantity, written: str) -> bool:
    """Whether `text` states `amount`, written as `written` (such as `1 in`): the same quantity in any unit, to
    the precision the coarser of the two shows, feet and inches and fractions included; or its written number
    alone (a table whose header names the unit), unless the number only names a table, a clause or a page."""
    number, _, unit = written.strip().partition(" ")
    alike = [a for a in quantities(text) if a.quantity.dim == amount.dim]
    if any(same_as_shown(tuple(a.text.split(" ", 1)), (number, unit)) for a in alike):
        return True
    if any(same_as_shown(length, (number, unit)) for length in _imperial(text)):
        return True
    try:
        return float(number.replace(",", "")) in _plain_numbers(text)
    except ValueError:
        return False
