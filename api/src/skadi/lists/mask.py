"""Describe a list without its content, for the model that says what each column holds.

Every letter becomes A or a, and every digit 9. Only titles and short codes such as M40 stay.
"""

import re
from collections import Counter
from typing import Annotated

from pydantic import AfterValidator, Field

from skadi.fields import Body
from skadi.lists.table import Column, Table

MAX_COLUMNS = 24
_SHAPES = 6
_CODES = 12
_WIDTH = 40
_LONG_NUMBER = re.compile(r"\d{4}")
# Sexes, age groups, and those who did not finish. A bib such as F12 and a club such as ACB21 look
# like a code and are not in this list. sports-scraper has the same list, and drops the rest too.
_KNOWN_CODES = frozenset(
    {"M", "F", "H", "D", "SEN", "JUN", "JUV", "VET", "DNF", "DNS", "DSQ", "DQ"}
)

_AGE_GROUP = re.compile(
    r"(?:[MFHDUV]|VM|VF|SM|SF|MV|FV|VET[MF]?|SEN|MAST|SUB)(?:1[4-9]|2[0-3]|[2-9][05])"
)


def _is_code(word: str) -> bool:
    """Tell whether a word is one of the known codes."""
    return word in _KNOWN_CODES or _AGE_GROUP.fullmatch(word) is not None


def _of_the_list(codes: list[str]) -> list[str]:
    """Drop a code that could name a runner or a club. An old browser may still send it."""
    return [code for code in codes if _is_code(code)]


Shape = Annotated[str, Field(max_length=_WIDTH, pattern=r"^(?:[Aa9]|[^\p{L}\p{N}])*$")]
Code = Annotated[str, Field(max_length=12, pattern=r"^(?:[A-Z]{1,3}|[A-Z]{1,5}\d{2})$")]
Title = Annotated[str, Field(max_length=_WIDTH)]


class MaskedColumn(Body):
    """What may leave this service about a column."""

    header: Title = ""
    hint: Title = ""
    shapes: Annotated[list[Shape], Field(max_length=_SHAPES)] = []
    codes: Annotated[list[Code], Field(max_length=_CODES), AfterValidator(_of_the_list)] = []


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


def _title(text: str) -> str:
    """Return a title. One with a long number is not a title."""
    return "" if _LONG_NUMBER.search(text) else text[:_WIDTH].strip()


def _codes(values: list[str]) -> list[str]:
    """Find the known codes that are in two rows or more. One row alone could be somebody."""
    rows = Counter(word for value in values for word in set(value.split()))
    return sorted(word for word, count in rows.items() if count > 1 and _is_code(word))[:_CODES]


def _column(column: Column, values: list[str]) -> MaskedColumn:
    """Describe one column with a few of its values."""
    filled = [value for value in values if value.strip()]
    return MaskedColumn(
        header=_title(column.title),
        hint=_title(column.part),
        shapes=list(dict.fromkeys(shape(value) for value in filled))[:_SHAPES],
        codes=_codes(filled),
    )


def masked(table: Table) -> list[MaskedColumn]:
    """Describe the columns of a list."""
    return [
        _column(column, [row[at] for row in table.rows])
        for at, column in enumerate(table.columns[:MAX_COLUMNS])
    ]
