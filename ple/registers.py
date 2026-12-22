"""Registers of requirements among the deliverables: tables that list what the work was engineered to, each row
a requirement with the document and clause it comes from. They are told by their columns, not by their names.
"""

import posixpath
import re
from collections import Counter
from dataclasses import dataclass

from ple.readback import HEADER_SEARCH_ROWS, Content, Table

_WHAT = re.compile(r"requirement|constraint", re.IGNORECASE)
_ID = re.compile(
    r"(?:^|[\s_-])(?:id|no|number|ref|type|kind|status)\.?$", re.IGNORECASE
)  # "requirement_id" holds no text
# the columns that say where a requirement comes from, the best one to count first
_SOURCES = tuple(re.compile(word, re.IGNORECASE) for word in ("document", "source", "standard", "clause"))
CITED_CHARS = 60
HEADER_CELLS = 3  # a row with fewer filled cells is a title or a label, in a table that has this many


@dataclass(frozen=True)
class Register:
    name: str  # the file's name, then the zip member or the sheet
    header: tuple[str, ...]
    rows: tuple[tuple[str, ...], ...]  # the rows under the header that hold anything
    cited: tuple[tuple[str, int], ...]  # what the source column names, the most frequent first


def _header(grid: tuple[tuple[str, ...], ...]) -> tuple[int, int] | None:
    """(row, source column) of the table's header when it names a requirement and where it comes from, else None.

    The header is the first row with three filled cells, or as many as the table has when that is fewer: titles
    and labels stand above it. No later row is tried, because the rows of any schedule may speak of requirements
    and standards."""
    filled = [sum(bool(cell.strip()) for cell in row) for row in grid[:HEADER_SEARCH_ROWS]]
    least = min(HEADER_CELLS, max(filled, default=0))
    at = next((n for n, count in enumerate(filled) if count >= least > 0), None)
    if at is None:
        return None
    what = [i for i, cell in enumerate(grid[at]) if _WHAT.search(cell) and not _ID.search(cell.strip())]
    for source in _SOURCES if what else ():
        for i, cell in enumerate(grid[at]):
            if i not in what and len(cell) <= CITED_CHARS and source.search(cell):
                return at, i
    return None


def _register(path: str, table: Table) -> Register | None:
    found = _header(table.grid)
    if found is None:
        return None
    at, column = found
    rows = tuple(row for row in table.grid[at + 1 :] if any(cell.strip() for cell in row))
    named = (" ".join(row[column].split())[:CITED_CHARS] for row in rows)
    cited = tuple(Counter(name for name in named if name).most_common())
    part = table.name.replace(":", ": ")
    name = posixpath.basename(path) + (f": {part}" if part else "")
    return Register(name, table.grid[at], rows, cited)


def find(contents: dict[str, Content]) -> list[Register]:
    """The registers among the tables of `contents`, what each deliverable file (by path) was read back to hold."""
    found = (_register(path, table) for path, content in contents.items() for table in content.tables)
    return [register for register in found if register is not None]
