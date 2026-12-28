"""Which column of a list holds what, from its titles."""

import re
from typing import Annotated, Literal

from pydantic import BaseModel, Field

from skadi.lists.names import fold
from skadi.lists.table import Cell, Column, Table, flatten, read_rows

# The first title of a list that the table has wins. `resultList.ts` has the same words.
TITLES: dict[str, tuple[str, ...]] = {
    "name": ("nome", "nome do atleta", "atleta", "participante", "name", "athlete", "runner"),
    "bib": ("dorsal", "n dorsal", "no dorsal", "num dorsal", "bib", "numero", "num", "peito"),
    "time": (
        *("tempo chip", "tempo liquido", "tempo real", "chip", "chip time", "net time"),
        *("tempo oficial", "tempo final", "tempo prova", "tempo", "time", "gun time"),
    ),
    "rank": (
        *("class geral", "classificacao geral", "pos geral", "geral", "class", "classificacao"),
        *("posicao", "pos", "lugar", "overall", "rank", "position", "place"),
    ),
    "gender_rank": (
        *("class sexo", "class genero", "pos sexo", "pos genero", "pos gen", "pos m f"),
        *("gender rank", "gender position"),
    ),
    "category_rank": (
        *("class escalao", "pos escalao", "class esc", "pos esc", "pos cat"),
        *("category rank", "category position"),
    ),
    "category": ("escalao", "esc", "categoria", "cat", "category", "age group"),
}
KNOWN = frozenset(title for titles in TITLES.values() for title in titles)

_HEAD_ROWS = 5
_VALUE = re.compile(r"\d+(?:[:h]\d{2}.*)?")


class ColumnRoles(BaseModel):
    """The number of the column that holds each thing, in the words of sports-scraper."""

    # One column with the whole name, or the given name and then the family name.
    name: Annotated[list[int], Field(min_length=1, max_length=2)]
    time: int
    chip_time: int | None = None
    two_part_time: Literal["minutes_seconds", "hours_minutes"] | None = None
    bib: int | None = None
    rank: int | None = None
    gender_rank: int | None = None
    category_rank: int | None = None
    gender: int | None = None
    category: int | None = None
    team: int | None = None
    status: int | None = None


def _find(columns: list[Column], role: str) -> int | None:
    """Find the column with the best title. The name of a part says more than a shared title."""
    for title in TITLES[role]:
        for at, column in enumerate(columns):
            if fold(column.part or column.title) == title:
                return at
    # The first part of a cell has the title of the column when no part has a better name.
    titles = [fold(column.title) for column in columns]
    return next((titles.index(title) for title in TITLES[role] if title in titles), None)


def roles_by_title(columns: list[Column]) -> ColumnRoles | None:
    """Read the titles. Without a name and a time nobody can use the list."""
    found = {role: _find(columns, role) for role in TITLES}
    name, time = found.pop("name"), found.pop("time")
    if name is None or time is None:
        return None
    others = {role: at for role, at in found.items() if at not in {None, name, time}}
    return ColumnRoles.model_validate({"name": [name], "time": time, **others})


def _is_head(row: list[Cell]) -> bool:
    """Tell whether a row holds titles. A row with a time or a plain number is a runner."""
    texts = [cell.text() for cell in row]
    return any(fold(text) in KNOWN for text in texts) and not any(map(_VALUE.fullmatch, texts))


def table_of(page: str) -> Table | None:
    """Return the list of a page, or nothing when it has no rows."""
    rows = [row for row in read_rows(page) if len(row) > 1]
    heads = (at for at, row in enumerate(rows[:_HEAD_ROWS]) if _is_head(row))
    at = next(heads, -1)
    body = rows[at + 1 :]
    return flatten(rows[at] if at >= 0 else [], body) if body else None
