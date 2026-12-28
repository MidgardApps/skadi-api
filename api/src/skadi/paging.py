"""Pages of a list of races. A cursor is opaque to clients: it names the last race of a page."""

import base64
import binascii
import hashlib
import math
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from typing import Annotated
from uuid import UUID

from fastapi import Depends, Query

from skadi.errors import ApiError

MOST = 500
Limit = Annotated[int, Query(ge=1, le=MOST, description="Items on the page.")]
Cursor = Annotated[
    str | None,
    Query(max_length=200, description="Where the page starts, from the page before."),
]
NEXT_HEADER = {
    "X-Next-Cursor": {
        "description": "Cursor of the next page. It is missing on the last page.",
        "schema": {"type": "string"},
    }
}


@dataclass(frozen=True)
class Position:
    """Every value that a list of races is sorted by. The id is last, because it is unique."""

    total: float
    day: date
    race_id: UUID

    @property
    def rank(self) -> tuple[float, date, UUID]:
        """Return the values for an ascending sort. The best score comes first."""
        return (-self.total, self.day, self.race_id)


def _mark(scope: Sequence[object]) -> str:
    """Return a short digest of the filter and the sort order that a cursor belongs to."""
    return hashlib.sha256(repr(tuple(scope)).encode()).hexdigest()[:12]


def encode(last: Position, scope: Sequence[object]) -> str:
    """Write the cursor of the page after a race."""
    parts = (_mark(scope), repr(last.total), last.day.isoformat(), last.race_id.hex)
    return base64.urlsafe_b64encode("|".join(parts).encode()).decode().rstrip("=")


def _read(cursor: str, scope: Sequence[object]) -> Position:
    """Read the parts of a cursor. Any other text raises `ValueError`."""
    text = base64.urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4)).decode("ascii")
    mark, total, day, race_id = text.split("|")
    if mark != _mark(scope) or not math.isfinite(float(total)):
        raise ValueError("another list")
    return Position(float(total), date.fromisoformat(day), UUID(race_id))


@dataclass(frozen=True)
class Page:
    """Which part of a list a request asks for."""

    limit: int
    cursor: str | None

    def after(self, scope: Sequence[object]) -> Position | None:
        """Return the race before the page. A cursor of another list or filter is refused."""
        if self.cursor is None:
            return None
        try:
            return _read(self.cursor, scope)
        except (binascii.Error, ValueError):
            raise ApiError(422, "invalid_cursor", "Esta página não existe.") from None


def page_of(limit: Limit = MOST, cursor: Cursor = None) -> Page:
    """Read the query of a page."""
    return Page(limit, cursor)


Paging = Annotated[Page, Depends(page_of)]
