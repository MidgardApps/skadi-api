"""The question about the columns of a list, and the checks of an answer.

Only titles and masked values are used.
"""

import hashlib
import json
import re

from skadi.lists.layout import LayoutQuestion, exist
from skadi.lists.mask import MaskedColumn
from skadi.lists.roles import ColumnRoles
from skadi.llm.transport import Question
from skadi.llm.wire import wire_schema

# Part of the identity of an answer. Raise it when the prompt or the checks change.
_VERSION = 1
_TIME = re.compile(r"9{1,2}\s*[:hH'.]\s*99")
_NUMBER = re.compile(r"9+\D{0,2}$")
_WORD = re.compile(r"[Aa]{2}")

_PROMPT = (
    "You get the columns of a list of running race results. Each line is one column: its "
    "number, its title, the name that the page gives it, codes that appear in it, and the "
    "shapes of some values. In a shape, A is a capital letter, a is a small letter, and 9 is a "
    "digit. Say which column holds each thing. "
    "name is the column with the whole name of the runner, or the column of the given name and "
    "then the column of the family name. "
    "time is the official finish time. chip_time is the net time, only when the list has both. "
    "A pace, a speed, a gap to the winner, and a split are not a finish time. "
    "two_part_time says how to read a time with two parts. Leave it out when every time has "
    "three parts. "
    "rank is the overall place, gender_rank the place within the sex, and category_rank the "
    "place within the age group. category, team, bib, and status are what their names say. "
    "Leave out what the list does not have, and never give one column two roles."
)


def question_about(body: LayoutQuestion) -> Question:
    """Write the columns for the model, one on each line."""
    lines = "\n".join(
        json.dumps({"column": number, **column.model_dump()}, ensure_ascii=False)
        for number, column in enumerate(body.columns)
    )
    return Question(_PROMPT, lines, wire_schema(ColumnRoles))


def _used(roles: ColumnRoles) -> list[int]:
    """Return the columns that have a role. A column with two is there twice."""
    single = roles.model_dump(exclude={"name", "two_part_time"}, exclude_none=True)
    return [*roles.name, *single.values()]


def _holds(column: MaskedColumn, kind: re.Pattern[str]) -> bool:
    """Tell whether at least half of the values start like this."""
    filled = [shape for shape in column.shapes if shape.strip()]
    matching = sum(kind.match(item.strip()) is not None for item in filled)
    return bool(filled) and 2 * matching >= len(filled)


def fits(roles: ColumnRoles, columns: list[MaskedColumn]) -> bool:
    """Check an answer against what the columns show."""
    used = _used(roles)
    if len(set(used)) != len(used) or not exist(roles, len(columns)):
        return False
    expected: list[tuple[re.Pattern[str], list[int | None]]] = [
        (_WORD, [*roles.name]),
        (_TIME, [roles.time, roles.chip_time]),
        (_NUMBER, [roles.rank, roles.gender_rank, roles.category_rank]),
    ]
    return all(
        _holds(columns[at], kind) for kind, places in expected for at in places if at is not None
    )


def _kind(column: MaskedColumn) -> str:
    """Say roughly what a column holds, so lists without titles are told apart."""
    for name, kind in (("time", _TIME), ("number", _NUMBER), ("text", _WORD)):
        if _holds(column, kind):
            return name
    return "other"


def digest_of(body: LayoutQuestion) -> bytes:
    """Identify a list by its site, its titles, and the kind of each column."""
    columns = [
        [" ".join(item.header.casefold().split()), item.hint.casefold(), _kind(item)]
        for item in body.columns
    ]
    return hashlib.sha256(json.dumps([_VERSION, body.platform, columns]).encode()).digest()
