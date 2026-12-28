"""Read lists, races, and news from the API of sports-scraper."""

from collections.abc import Iterator
from datetime import datetime
from uuid import UUID

from pydantic import BaseModel

from skadi.catalog.client import Fetch, SourceDown, SourceRefused
from skadi.catalog.facts import Facts
from skadi.logging import log

_PAGE = "100"


class _Listed(BaseModel):
    """The part of a list entry that the copy needs."""

    id: UUID


class _Page(BaseModel):
    """One page of races."""

    items: list[_Listed]
    next_cursor: str | None = None


class Change(BaseModel):
    """One entry of the change feed."""

    id: UUID
    event_id: UUID
    change_type: str
    old_value: str
    new_value: str
    detected_at: datetime


class ChangePage(BaseModel):
    """One page of the change feed, and the place after it."""

    items: list[Change]
    next_cursor: str | None = None
    # Set on every page since scraper 1.6.0.
    resume_cursor: str | None = None


class Elevation(BaseModel):
    """Distance in kilometres and height in metres, point by point."""

    samples: list[tuple[float, float]]


def _next(page_cursor: str | None, seen: set[str]) -> str | None:
    """Return the cursor of the next page. A cursor that came before stops the read."""
    if page_cursor is None or page_cursor == "":
        return None
    if page_cursor in seen:
        raise SourceDown("the cursor of the calendar does not move")
    seen.add(page_cursor)
    return page_cursor


def listed_ids(fetch: Fetch, updated_since: datetime | None) -> Iterator[UUID]:
    """Yield the ids of the races, or of those that changed since a moment."""
    params = {"limit": _PAGE}
    if updated_since is not None:
        params["updated_since"] = updated_since.isoformat()
    seen: set[str] = set()
    while True:
        page = _Page.model_validate_json(fetch("/events", params))
        yield from (item.id for item in page.items)
        cursor = _next(page.next_cursor, seen)
        if cursor is None:
            return
        params["cursor"] = cursor


def changes(fetch: Fetch, since: datetime, resume: str = "") -> Iterator[ChangePage]:
    """Yield the pages of the change feed, oldest first.

    Args:
        fetch: Reader of the calendar.
        since: Where to start without a cursor, or with one that the calendar refuses.
        resume: The `resume_cursor` of an earlier read.

    Yields:
        The pages after that place.
    """
    page, params = _first_changes(fetch, since, resume)
    seen: set[str] = set()
    while True:
        yield page
        cursor = _next(page.next_cursor, seen)
        if cursor is None:
            return
        params["cursor"] = cursor
        page = _change_page(fetch, params)


def _first_changes(fetch: Fetch, since: datetime, resume: str) -> tuple[ChangePage, dict[str, str]]:
    """Return the first page and the parameters that gave it."""
    if resume:
        params = {"limit": _PAGE, "cursor": resume}
        try:
            return _change_page(fetch, params), params
        except SourceRefused:
            log("change cursor refused")
    params = {"limit": _PAGE, "since": since.isoformat()}
    return _change_page(fetch, params), params


def _change_page(fetch: Fetch, params: dict[str, str]) -> ChangePage:
    """Read one page of the change feed."""
    return ChangePage.model_validate_json(fetch("/events/changes", params))


def read_facts(fetch: Fetch, event_id: UUID) -> Facts:
    """Read one race."""
    facts = Facts.model_validate_json(fetch(f"/events/{event_id}", {}))
    facts.clean()
    return facts


def read_elevation(fetch: Fetch, distance_id: UUID) -> Elevation:
    """Read the height profile of a distance."""
    return Elevation.model_validate_json(fetch(f"/distances/{distance_id}/elevation", {}))
