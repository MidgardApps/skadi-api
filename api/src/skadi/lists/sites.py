"""Find the lists of a race, and the pages of each list."""

import re
from dataclasses import dataclass
from html.parser import HTMLParser
from urllib.parse import parse_qs, urlencode, urljoin, urlsplit

from skadi.lists.names import fold

_KM = re.compile(r"(\d{1,3}(?:[.,]\d{1,3})?)\s*k(?:m|ms)?\b", re.IGNORECASE)
_PAGE = re.compile(r"data-pagina=\"(\d{1,4})\"")
_MAX_LISTS = 12


@dataclass(frozen=True)
class Listing:
    """One list of a race."""

    address: str
    title: str = ""

    def kilometres(self) -> float | None:
        """Return the distance that the title names."""
        found = _KM.search(self.title)
        return float(found[1].replace(",", ".")) if found else None


class _Choices(HTMLParser):
    """Collect one kind of element inside one other element, with its value and its text."""

    def __init__(self, inside: tuple[str, str, str], wanted: tuple[str, str]) -> None:
        """Say where to look, as tag, attribute, and value, and what for, as tag and attribute."""
        super().__init__()
        self._inside, self._wanted = inside, wanted
        self._depth = 0
        self._is_open = False
        self.found: list[tuple[str, str]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        """Enter the outer element, or keep a wanted one."""
        given = dict(attrs)
        name, attribute, value = self._inside
        if tag == name and (self._depth or given.get(attribute) == value):
            self._depth += 1
        if self._depth and tag == self._wanted[0]:
            self._is_open = True
            self.found.append((given.get(self._wanted[1]) or "", ""))

    def handle_endtag(self, tag: str) -> None:
        """Leave an element."""
        if tag == self._inside[0] and self._depth:
            self._depth -= 1
        if tag in {self._inside[0], self._wanted[0]}:
            self._is_open = False

    def handle_data(self, data: str) -> None:
        """Keep the text of the open element."""
        if self._is_open:
            value, text = self.found[-1]
            self.found[-1] = (value, " ".join(f"{text} {data}".split()))


def _choices(page: str, inside: tuple[str, str, str], wanted: tuple[str, str]) -> list[Listing]:
    """Read the elements of a page that have a value."""
    reader = _Choices(inside, wanted)
    reader.feed(page)
    return [Listing(value, text) for value, text in reader.found if value]


def _with(address: str, **values: str) -> str:
    """Set parameters of an address."""
    parts = urlsplit(address)
    query = {name: items[-1] for name, items in parse_qs(parts.query).items()} | values
    return parts._replace(query=urlencode(query)).geturl()


def host_of(address: str) -> str:
    """Return the name of a site without `www`."""
    return (urlsplit(address).hostname or "").removeprefix("www.")


def _offered(address: str, page: str) -> list[Listing]:
    """Return the lists that a page names. The address itself is the list on every other page."""
    if host_of(address) == "trilhoperdido.com":
        options = _choices(page, ("select", "name", "prv"), ("option", "value"))
        named = [Listing(_with(address, prv=item.address), item.title) for item in options]
        return named or [Listing(address)]
    event = parse_qs(urlsplit(address).query).get("e")
    if host_of(address) == "recordepessoal.pt" and event:
        # The page lists every race of the site. A race without results has no links.
        links = _choices(page, ("div", "id", f"panel{event[-1]}"), ("a", "href"))
        return [
            Listing(urljoin(address, item.address), item.title)
            for item in links
            if "class=" in item.address
        ]
    return [Listing(address)]


def lists_of(address: str, page: str) -> list[Listing]:
    """Return the lists of a race, without the ones of clubs."""
    single = [item for item in _offered(address, page) if "equipa" not in fold(item.title)]
    return single[:_MAX_LISTS]


def pages_of(listing: Listing, page: str) -> list[str]:
    """Return the addresses of the other pages of a list."""
    last = max((int(number) for number in _PAGE.findall(page)), default=1)
    name = {"recordepessoal.pt": "pagina", "trilhoperdido.com": "pag"}.get(host_of(listing.address))
    if name is None:
        return []
    return [_with(listing.address, **{name: str(number)}) for number in range(2, last + 1)]
