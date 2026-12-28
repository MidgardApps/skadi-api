"""Describe a list without its content, for the model that says what each column holds.

Every letter becomes A or a, and every digit 9. Only titles and short codes such as M40 stay.
"""

import re
from typing import Annotated

from pydantic import Field

from skadi.fields import Body
from skadi.lists.table import Column, Table

MAX_COLUMNS = 24
_SHAPES = 6
_CODES = 12
_WIDTH = 40
_LONG_NUMBER = re.compile(r"\d{4}")
_CODE = re.compile(r"[A-Z]{1,5}\d{2}")
# Sexes, age groups, and those who did not finish.
_KNOWN_CODES = frozenset(
    {"M", "F", "H", "D", "SEN", "JUN", "JUV", "VET", "DNF", "DNS", "DSQ", "DQ"}
)

Shape = Annotated[str, Field(max_length=_WIDTH, pattern=r"^(?:[Aa9]|[^\p{L}\p{N}])*$")]
Code = Annotated[str, Field(max_length=12, pattern=r"^(?:[A-Z]{1,3}|[A-Z]{1,5}\d{2})$")]
Title = Annotated[str, Field(max_length=_WIDTH)]


class MaskedColumn(Body):
    """What may leave this service about a column."""

    header: Title = ""
    hint: Title = ""
    shapes: Annotated[list[Shape], Field(max_length=_SHAPES)] = []
    codes: Annotated[list[Code], Field(max_length=_CODES)] = []


def shape(text: str) -> str:
    """Hide a text and keep its form."""
    return "".join(_hidden(letter) for letter in " ".join(text.split()))[:_WIDTH]


def _hidden(letter: str) -> str:
    """Hide one character. Spaces and punctuation stay."""
    if letter.isalpha():
        return "A" if letter.isupper() else "a"
    if letter.isnumeric():
        return "9"
    return letter if re.fullmatch(r"\W|_", letter) else ""


def _is_code(word: str) -> bool:
    """Tell whether a word is one of the known codes, or letters with two digits."""
    return word in _KNOWN_CODES or _CODE.fullmatch(word) is not None


def _title(text: str) -> str:
    """Return a title. One with a long number is not a title."""
    return "" if _LONG_NUMBER.search(text) else text[:_WIDTH].strip()


def _column(column: Column, values: list[str]) -> MaskedColumn:
    """Describe one column with a few of its values."""
    filled = [value for value in values if value.strip()]
    codes = sorted({word for value in filled for word in value.split() if _is_code(word)})
    return MaskedColumn(
        header=_title(column.title),
        hint=_title(column.part),
        shapes=list(dict.fromkeys(shape(value) for value in filled))[:_SHAPES],
        codes=codes[:_CODES],
    )


def masked(table: Table) -> list[MaskedColumn]:
    """Describe the columns of a list."""
    return [
        _column(column, [row[at] for row in table.rows])
        for at, column in enumerate(table.columns[:MAX_COLUMNS])
    ]
