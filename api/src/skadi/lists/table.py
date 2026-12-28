"""Read the tables of a page. A cell with several parts, such as a name and a club, is split."""

import re
from dataclasses import dataclass, field
from html.parser import HTMLParser

_VOID = frozenset(
    {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "wbr"}
)
_HIDDEN = frozenset({"script", "style", "template"})


@dataclass(frozen=True)
class Column:
    """A column, or one part of its cells."""

    title: str = ""
    # What the page calls this part, such as "escalao". Empty when the cells have one part.
    part: str = ""


@dataclass
class Table:
    """The columns of a list, and its rows as text."""

    columns: list[Column]
    rows: list[list[str]]


@dataclass
class Cell:
    """The parts of one cell, by the class of the element that holds them."""

    parts: dict[str, str] = field(default_factory=dict)

    def add(self, part: str, text: str) -> None:
        """Add text to a part."""
        self.parts[part] = f"{self.parts.get(part, '')} {text}".strip()

    def text(self) -> str:
        """Return the whole text."""
        return " ".join(self.parts.values())


type Rows = list[list[Cell]]


class _Reader(HTMLParser):
    """Collect the rows of each table that is not inside another one."""

    def __init__(self) -> None:
        """Start outside a table."""
        super().__init__()
        self.tables: list[Rows] = []
        # The open elements, with the first class of each one.
        self._open: list[tuple[str, str]] = []
        self._cell: Cell | None = None
        self._cell_depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        """Open a table, a row, a cell, or a part of a cell."""
        if tag in _VOID:
            return
        names = (dict(attrs).get("class") or "").split()
        self._open.append((tag, names[0] if names else ""))
        if sum(name == "table" for name, _ in self._open) == 1:
            self._start(tag)

    def _start(self, tag: str) -> None:
        """Start a table, a row, or a cell."""
        if tag == "table":
            self.tables.append([])
        elif tag == "tr":
            self.tables[-1].append([])
        elif tag in {"td", "th"} and self.tables[-1]:
            self._cell, self._cell_depth = Cell(), len(self._open)
            self.tables[-1][-1].append(self._cell)

    def handle_endtag(self, tag: str) -> None:
        """Close an element, with everything that the page forgot to close inside it."""
        at = next((n for n in range(len(self._open) - 1, -1, -1) if self._open[n][0] == tag), None)
        if at is None:
            return
        del self._open[at:]
        if len(self._open) < self._cell_depth:
            self._cell = None

    def handle_data(self, data: str) -> None:
        """Add text to the open cell, under the class of the closest element."""
        text = " ".join(data.split())
        if self._cell is None or not text or any(tag in _HIDDEN for tag, _ in self._open):
            return
        inside = [name for _, name in self._open[self._cell_depth :] if name]
        self._cell.add(inside[-1] if inside else "", text)


def read_rows(page: str) -> Rows:
    """Return the rows of the longest table of a page."""
    reader = _Reader()
    reader.feed(page)
    reader.close()
    return max(reader.tables, key=len, default=[])


def _cell(row: list[Cell], at: int) -> Cell:
    """Return a cell, also of a row that is too short."""
    return row[at] if at < len(row) else Cell()


def _parts(rows: Rows, at: int) -> list[str]:
    """Return the names of the parts that the cells of a column have."""
    return list(dict.fromkeys(part for row in rows for part in _cell(row, at).parts)) or [""]


def flatten(head: list[Cell], rows: Rows) -> Table:
    """Give each part of the cells a column of its own."""
    parts = {at: _parts(rows, at) for at in range(max(map(len, rows), default=0))}
    places = [(at, part) for at, names in parts.items() for part in names]
    return Table(
        [
            Column(_cell(head, at).text(), _word(part) if len(parts[at]) > 1 else "")
            for at, part in places
        ],
        [[_cell(row, at).parts.get(part, "") for at, part in places] for row in rows],
    )


def _word(name: str) -> str:
    """Write the class of an element as words."""
    return re.sub(r"[\W_]+", " ", name).strip()
