"""What the results job needs from outside: public pages, and the layout of an unknown list."""

from dataclasses import dataclass

from skadi.config import Settings
from skadi.lists.layout import AskLayout, http_layouts
from skadi.lists.pages import PageRefused, ReadPage, http_pages


def _nothing(_address: str) -> str:
    """Refuse every page."""
    raise PageRefused("off")


@dataclass(frozen=True)
class ListSource:
    """Both questions. Tests answer them from memory."""

    read: ReadPage = _nothing
    ask: AskLayout = lambda _question: None


def http_lists(settings: Settings) -> ListSource:
    """Connect to the sites and to the calendar. Without the setting, no page is ever read."""
    read = http_pages() if settings.results_fetch else _nothing
    return ListSource(read, http_layouts(settings))
