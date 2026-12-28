"""Open the pages of one race within one budget, and remember what went wrong."""

from dataclasses import dataclass, field

from skadi.jobs.alive import beat
from skadi.lists.match import Match
from skadi.lists.pages import PageRefused, is_allowed
from skadi.lists.source import ListSource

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


class Visits:
    """Counts the pages of one race. A page that fails leaves the others."""

    def __init__(self, source: ListSource, reading: Reading) -> None:
        """Start with the whole budget."""
        self._source = source
        self._reading = reading
        self._pages = 0

    def may_go_on(self) -> bool:
        """Tell whether the budget has a page left."""
        return self._pages < _MAX_PAGES

    def open(self, address: str) -> str | None:
        """Read a page, and say that the worker is alive."""
        if not is_allowed(address):
            self._reading.unread = True
            return None
        self._pages += 1
        beat()
        try:
            return self._source.read(address)
        except PageRefused as refused:
            if refused.final:
                self._reading.unread = True
            else:
                self._reading.failed = refused
            return None
