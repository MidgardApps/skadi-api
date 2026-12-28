"""Read the lists of one race and find the athletes in them."""

from dataclasses import dataclass, field

from skadi.catalog.distances import Distance
from skadi.jobs.alive import beat
from skadi.lists.layout import LayoutQuestion
from skadi.lists.lines import Line, is_sound, read_lines
from skadi.lists.mask import MAX_COLUMNS, masked
from skadi.lists.match import Match, Wanted, match_lines, near
from skadi.lists.names import fold
from skadi.lists.pages import PageRefused, is_allowed
from skadi.lists.roles import ColumnRoles, roles_by_title, table_of
from skadi.lists.sites import Listing, host_of, lists_of, pages_of
from skadi.lists.source import ListSource
from skadi.lists.table import Column, Table

# With the pause of the reader, one race takes at most two minutes.
_MAX_PAGES = 40


@dataclass(frozen=True)
class Found:
    """An athlete in a list, with what the list says about itself."""

    match: Match
    kilometres: float | None
    # Known only when the whole list was read.
    finishers: int | None


@dataclass
class Reading:
    """What one race gave."""

    found: list[Found] = field(default_factory=list)
    # Nobody understood the columns of a list, or its page may never be read.
    unread: bool = False
    # The last page that failed and may work later.
    failed: PageRefused | None = None


class RaceReader:
    """Reads the lists of one race, with one budget of pages."""

    def __init__(
        self, source: ListSource, wanted: list[Wanted], distances: list[Distance] | None = None
    ) -> None:
        """Start with everybody still to find."""
        self._source = source
        self._distances = distances or []
        self._left = list(wanted)
        self._pages = 0
        self._roles: dict[tuple[Column, ...], ColumnRoles | None] = {}
        self.reading = Reading()

    def read(self, address: str, kilometres: float | None = None) -> None:
        """Read every list behind an address that can hold somebody who is still missing."""
        page = self._get(address)
        for listing in lists_of(address, page) if page is not None else []:
            length = kilometres or self._length(listing)
            wanted = [item for item in self._left if _may_run(item, length)]
            if wanted and self._pages < _MAX_PAGES:
                first = page if listing.address == address else self._get(listing.address)
                if first is not None:
                    self._take(listing, first, wanted, length)

    def _length(self, listing: Listing) -> float | None:
        """Read the length in a title, or the name of a distance, such as "Trail Longo"."""
        title = f" {fold(listing.title)} "
        named = [item for item in self._distances if f" {fold(item.name)} " in title]
        longest = max(named, key=lambda item: len(item.name), default=None)
        return listing.kilometres() or (longest.distance_km if longest else None)

    def _get(self, address: str) -> str | None:
        """Read a page, and say that the worker is alive. A page that fails leaves the others."""
        if not is_allowed(address):
            self.reading.unread = True
            return None
        self._pages += 1
        beat()
        try:
            return self._source.read(address)
        except PageRefused as refused:
            if refused.final:
                self.reading.unread = True
            else:
                self.reading.failed = refused
            return None

    def _take(
        self, listing: Listing, first: str, wanted: list[Wanted], length: float | None
    ) -> None:
        """Find athletes in a list. Whoever is certain is not looked for again."""
        lines, finishers = self._collect(listing, first, wanted)
        matches = match_lines(lines, wanted)
        self.reading.found += [Found(match, length, finishers) for match in matches]
        sure = [match.wanted for match in matches if match.certain]
        self._left = [item for item in self._left if item not in sure]

    def _collect(
        self, listing: Listing, first: str, wanted: list[Wanted]
    ) -> tuple[list[Line], int | None]:
        """Read a list page by page until everybody is found, and count who finished."""
        lines = self._lines(listing, first)
        waiting, whole = pages_of(listing, first) if lines else [], True
        while waiting and self._may_go_on(lines, wanted):
            page = self._get(waiting.pop(0))
            more = self._lines(listing, page) if page is not None else []
            lines, whole = lines + more, whole and bool(more)
        return lines, _count_finishers(lines) if whole and not waiting else None

    def _may_go_on(self, lines: list[Line], wanted: list[Wanted]) -> bool:
        """Stop at the budget, or when nobody is missing or in doubt."""
        certain = sum(match.certain for match in match_lines(lines, wanted))
        return self._pages < _MAX_PAGES and certain < len(wanted)

    def _lines(self, listing: Listing, page: str) -> list[Line]:
        """Read the rows of a page. Nothing is taken from a list that is not understood."""
        table = table_of(page)
        if table is None:
            return []
        roles = self._understand(listing, table)
        lines = read_lines(table, roles) if roles else []
        if is_sound(table, lines):
            return lines
        self.reading.unread = True
        return []

    def _understand(self, listing: Listing, table: Table) -> ColumnRoles | None:
        """Say what the columns hold: by their titles, or else by the model of the calendar."""
        known = tuple(table.columns)
        if known not in self._roles:
            roles = roles_by_title(table.columns)
            if roles is None or not is_sound(table, read_lines(table, roles)):
                roles = self._ask(listing, table)
            self._roles[known] = roles
        return self._roles[known]

    def _ask(self, listing: Listing, table: Table) -> ColumnRoles | None:
        """Ask with masked columns only."""
        if not 2 <= len(table.columns) <= MAX_COLUMNS:
            return None
        question = LayoutQuestion(platform=host_of(listing.address), columns=masked(table))
        return self._source.ask(question)


def _may_run(wanted: Wanted, length: float | None) -> bool:
    """Tell whether an athlete can be in a list of this length."""
    return length is None or wanted.kilometres is None or near(length, wanted.kilometres)


def _count_finishers(lines: list[Line]) -> int | None:
    """Count the times of a list that was read to its end."""
    return sum(line.seconds is not None for line in lines) or None
