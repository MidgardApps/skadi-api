"""What the results jobs need from outside: public pages, and the layout of an unknown list."""

from dataclasses import dataclass

from skadi.config import Settings
from skadi.lists.layout import AskLayout
from skadi.lists.pages import PageRefused, ReadPage, http_pages, is_allowed, is_open


def _nothing(_address: str) -> str:
    """Refuse every page."""
    raise PageRefused("off")


@dataclass(frozen=True)
class ListSource:
    """Both questions. Tests answer them from memory."""

    # A page on one of the sites that the worker knows.
    read: ReadPage = _nothing
    # Without one, only lists with known titles are read. The jobs ask the model that was chosen.
    ask: AskLayout | None = None
    # A page that an athlete gave.
    read_given: ReadPage = _nothing


def http_lists(settings: Settings) -> ListSource:
    """Connect to the sites. Without the setting, no page is ever read."""
    if not settings.results_fetch:
        return ListSource()
    return ListSource(http_pages(is_allowed), read_given=http_pages(is_open))
