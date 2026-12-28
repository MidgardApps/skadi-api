"""Read the rows of a list, and tell whether the columns were understood."""

import re
from dataclasses import dataclass
from typing import Literal

from skadi.lists.names import fold
from skadi.lists.roles import ColumnRoles
from skadi.lists.table import Table

type Outcome = Literal["finished", "dnf", "dns"]

_TIME = re.compile(
    r"(?:(\d{1,3})[:h](?=[0-5]?\d[:m']))?(\d{1,3})[:m']([0-5]\d)(?:[.,]\d+)?s?\"?", re.ASCII
)
_HOURS = re.compile(r"(\d{1,2})[:h]([0-5]\d)", re.ASCII)
_RANK = re.compile(r"\s*(\d{1,6})\s*(?:[.ºª°/]|$)", re.ASCII)
# A place in the age group with its name, such as "3-M40".
_BOTH = re.compile(r"(\d{1,5})\s*[-–]\s*(\D.*)", re.ASCII)
_OUTCOMES: tuple[tuple[re.Pattern[str], Outcome], ...] = (
    (re.compile(r"\b(dns|nao partiu|nao compareceu|faltou)\b"), "dns"),
    (
        re.compile(
            r"\b(dnf|dnc|abandonou|abandono|desistiu|desistencia|retirado|desclassificado|dsq|dq)\b"
        ),
        "dnf",
    ),
)
# A list by gun time that shows chip times is out of order by the width of the start.
_SLACK_SECONDS = 180
_MOST = 0.8
_NEARLY_ALL = 0.95


@dataclass(frozen=True)
class Line:
    """One runner of a list. It never leaves the memory of the job."""

    name: str
    bib: str
    outcome: Outcome
    seconds: int | None
    rank: int | None
    gender_rank: int | None
    category_rank: int | None
    category: str


def parse_time(text: str, *, hours_first: bool = False) -> int | None:
    """Read 1:02:03, 48:10, 1h02m03, or with `hours_first` also 3:45 as hours and minutes."""
    bare = text.strip()
    if hours_first and (short := _HOURS.fullmatch(bare)):
        return int(short[1]) * 3600 + int(short[2]) * 60 or None
    found = _TIME.fullmatch(bare)
    if found is None:
        return None
    return int(found[1] or 0) * 3600 + int(found[2]) * 60 + int(found[3]) or None


def _outcome(text: str) -> Outcome:
    """Read why somebody has no time."""
    plain = fold(text)
    return next((name for words, name in _OUTCOMES if words.search(plain)), "finished")


def _rank(text: str) -> int | None:
    """Read a place."""
    found = _RANK.match(text)
    return int(found[1]) or None if found else None


def _line(row: list[str], roles: ColumnRoles) -> Line:
    """Read one row."""

    def cell(at: int | None) -> str:
        """Return a cell, or nothing for a column that the list does not have."""
        return row[at] if at is not None and 0 <= at < len(row) else ""

    hours_first = roles.two_part_time == "hours_minutes"
    seconds = parse_time(cell(roles.chip_time), hours_first=hours_first)
    seconds = seconds or parse_time(cell(roles.time), hours_first=hours_first)
    place, category = _rank(cell(roles.category_rank)), cell(roles.category)
    if both := _BOTH.fullmatch(category):
        place, category = place or int(both[1]), both[2]
    return Line(
        name=" ".join(cell(at) for at in roles.name).strip(),
        bib=cell(roles.bib).strip(),
        outcome="finished" if seconds else _outcome(" ".join(row)),
        seconds=seconds,
        rank=_rank(cell(roles.rank)),
        gender_rank=_rank(cell(roles.gender_rank)),
        category_rank=place,
        category=category[:40].strip(),
    )


def read_lines(table: Table, roles: ColumnRoles) -> list[Line]:
    """Read the rows that name somebody with a time, or with a reason to have none."""
    lines = [_line(row, roles) for row in table.rows]
    return [line for line in lines if line.name and (line.seconds or line.outcome != "finished")]


def _in_order(lines: list[Line]) -> bool:
    """Tell whether a better place has a better time."""
    placed = sorted((line.rank, line.seconds) for line in lines if line.rank and line.seconds)
    pairs = list(zip(placed, placed[1:], strict=False))
    right = sum(later[1] >= earlier[1] - _SLACK_SECONDS for earlier, later in pairs)
    return right >= _NEARLY_ALL * len(pairs)


def is_sound(table: Table, lines: list[Line]) -> bool:
    """Tell whether the columns were understood: most rows can be read, in the order of time."""
    if not lines or len(lines) < _MOST * len(table.rows):
        return False
    return all(any(map(str.isalpha, line.name)) for line in lines) and _in_order(lines)
