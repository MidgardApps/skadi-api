"""Read the lists of one race and find the athletes in them."""

from skadi.catalog.distances import Distance
from skadi.lists.columns import Columns
from skadi.lists.lengths import length_of, may_run
from skadi.lists.lines import Line
from skadi.lists.match import Wanted, match_lines
from skadi.lists.sites import Listing, lists_of, pages_of
from skadi.lists.source import ListSource
from skadi.lists.visits import Found, Reading, Visits


class RaceReader:
    """Reads the lists of one race, with one budget of pages."""

    def __init__(
        self, source: ListSource, wanted: list[Wanted], distances: list[Distance] | None = None
    ) -> None:
        """Start with everybody still to find."""
        self._distances = distances or []
        self._left = list(wanted)
        self.reading = Reading()
        self._visits = Visits(source, self.reading)
        self._columns = Columns(source, self.reading)

    def read(self, address: str, kilometres: float | None = None) -> None:
        """Read every list behind an address that can hold somebody who is still missing."""
        page = self._visits.open(address)
        for listing in lists_of(address, page) if page is not None else []:
            known = page if listing.address == address else None
            self._read_list(listing, known, kilometres or length_of(listing, self._distances))

    def _read_list(self, listing: Listing, page: str | None, length: float | None) -> None:
        """Read a list when somebody who is missing can be in it. Its first page may be known."""
        wanted = [item for item in self._left if may_run(item, length)]
        if wanted and self._visits.may_go_on():
            first = self._visits.open(listing.address) if page is None else page
            if first is not None:
                self._take(listing, first, wanted, length)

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
        lines = self._columns.lines(listing, first)
        waiting, whole = pages_of(listing, first) if lines else [], True
        while waiting and self._may_go_on(lines, wanted):
            page = self._visits.open(waiting.pop(0))
            more = self._columns.lines(listing, page) if page is not None else []
            lines, whole = lines + more, whole and bool(more)
        return lines, _count_finishers(lines) if whole and not waiting else None

    def _may_go_on(self, lines: list[Line], wanted: list[Wanted]) -> bool:
        """Stop at the budget, or when nobody is missing or in doubt."""
        certain = sum(match.certain for match in match_lines(lines, wanted))
        return self._visits.may_go_on() and certain < len(wanted)


def _count_finishers(lines: list[Line]) -> int | None:
    """Count the times of a list that was read to its end."""
    return sum(line.seconds is not None for line in lines) or None
