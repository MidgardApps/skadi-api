"""Turn the table of a page into lines, once somebody says what its columns hold."""

from skadi.lists.layout import LayoutQuestion
from skadi.lists.lines import Line, is_sound, read_lines
from skadi.lists.mask import MAX_COLUMNS, masked
from skadi.lists.roles import ColumnRoles, roles_by_title, table_of
from skadi.lists.sites import Listing, host_of
from skadi.lists.source import ListSource
from skadi.lists.table import Column, Table
from skadi.lists.visits import Reading


class Columns:
    """Remembers what the columns of the lists of one race hold, so each kind is asked once."""

    def __init__(self, source: ListSource, reading: Reading) -> None:
        """Start without an answer."""
        self._source = source
        self._reading = reading
        self._roles: dict[tuple[Column, ...], ColumnRoles | None] = {}

    def lines(self, listing: Listing, page: str) -> list[Line]:
        """Read the rows of a page. Nothing is taken from a list that is not understood."""
        table = table_of(page)
        if table is None:
            return []
        roles = self._understand(listing, table)
        lines = read_lines(table, roles) if roles else []
        if is_sound(table, lines):
            return lines
        self._reading.unread = True
        return []

    def _understand(self, listing: Listing, table: Table) -> ColumnRoles | None:
        """Say what the columns hold: by their titles, or else by the model."""
        known = tuple(table.columns)
        if known not in self._roles:
            roles = roles_by_title(table.columns)
            if roles is None or not is_sound(table, read_lines(table, roles)):
                roles = self._ask(listing, table)
            self._roles[known] = roles
        return self._roles[known]

    def _ask(self, listing: Listing, table: Table) -> ColumnRoles | None:
        """Ask with masked columns only."""
        if self._source.ask is None or not 2 <= len(table.columns) <= MAX_COLUMNS:
            return None
        question = LayoutQuestion(platform=host_of(listing.address), columns=masked(table))
        return self._source.ask(question)
