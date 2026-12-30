"""Which pages the worker may read, and how."""

import time
from collections.abc import Callable

import httpx
import pytest

from skadi.config import Settings
from skadi.lists.pages import PageRefused, Pages, is_allowed
from skadi.lists.source import http_lists

LIST = "https://recordepessoal.pt/resultados?class=1"
type Reply = Callable[[httpx.Request], httpx.Response]


def _pages(
    answer: Reply, robots: str = "", clock: Callable[[], float] = time.monotonic
) -> tuple[Pages, list[str]]:
    """Return a reader of made-up sites, and what it asked for."""
    asked: list[str] = []

    def reply(request: httpx.Request) -> httpx.Response:
        """Answer robots.txt, or the page."""
        asked.append(str(request.url))
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text=robots) if robots else httpx.Response(404)
        return answer(request)

    client = httpx.Client(transport=httpx.MockTransport(reply))
    return Pages(client, pause=0, clock=clock), asked


@pytest.mark.parametrize(
    ("address", "allowed"),
    [
        (LIST, True),
        ("http://www.trilhoperdido.com/classificacoes/x", True),
        ("https://stopandgo.net/x", False),
        ("https://lap2go.com/x", False),
        ("https://recordepessoal.pt.example.org/x", False),
        ("https://recordepessoal.pt:8443/x", False),
        ("https://ana@recordepessoal.pt/x", False),
        ("ftp://recordepessoal.pt/x", False),
        ("https://recordepessoal.pt:x/", False),
        ("https://127.0.0.1/x", False),
    ],
)
def test_only_listed_sites_are_read(address: str, *, allowed: bool) -> None:
    """The address comes from the calendar, so it proves nothing."""
    assert is_allowed(address) is allowed


def test_a_page_is_read_over_https_and_the_rules_once() -> None:
    """The certificate proves the site."""
    pages, asked = _pages(lambda _request: httpx.Response(200, text="olá"))
    assert [pages.read(LIST.replace("https", "http")), pages.read(LIST)] == ["olá", "olá"]
    assert asked == ["https://recordepessoal.pt/robots.txt", LIST, LIST]


def test_the_rules_are_read_again_after_a_day() -> None:
    """A worker runs for weeks, and a site can close meanwhile."""
    now = [0.0]
    pages, asked = _pages(lambda _request: httpx.Response(200), clock=lambda: now[0])
    for now[0] in (0.0, 86_399.0, 86_400.0):
        pages.read(LIST)
    assert asked == ["https://recordepessoal.pt/robots.txt", LIST, LIST] + [
        "https://recordepessoal.pt/robots.txt",
        LIST,
    ]


def test_robots_are_followed() -> None:
    """A site can change its mind."""
    rules = "User-agent: *\nDisallow: /resultados"
    pages, asked = _pages(lambda _request: httpx.Response(200), rules)
    with pytest.raises(PageRefused, match="robots"):
        pages.read(LIST)
    assert LIST not in asked


def test_a_redirect_must_stay_on_a_listed_site() -> None:
    """Otherwise a site could send the worker into the private network."""
    pages, asked = _pages(lambda _r: httpx.Response(302, headers={"location": "http://10.0.0.1/"}))
    with pytest.raises(PageRefused, match="site"):
        pages.read(LIST)
    assert not [address for address in asked if "10.0.0.1" in address]
    loop, _ = _pages(lambda _r: httpx.Response(302, headers={"location": "/resultados?class=1"}))
    with pytest.raises(PageRefused, match="redirects"):
        loop.read(LIST)


@pytest.mark.parametrize(
    ("reply", "why"),
    [
        (httpx.Response(500), "500"),
        (httpx.Response(200, content=b"x" * (4 * 1024 * 1024 + 1)), "size"),
    ],
)
def test_a_bad_reply_is_refused(reply: httpx.Response, why: str) -> None:
    """An error, and a page without an end."""
    pages, _ = _pages(lambda _request: reply)
    with pytest.raises(PageRefused, match=why):
        pages.read(LIST)


def test_a_site_that_is_down_is_refused() -> None:
    """Also when only its rules cannot be read."""

    def down(_request: httpx.Request) -> httpx.Response:
        """Fail."""
        raise httpx.ConnectError("down")

    pages, _ = _pages(down)
    with pytest.raises(PageRefused, match="ConnectError"):
        pages.read(LIST)
    broken = Pages(httpx.Client(transport=httpx.MockTransport(lambda _r: httpx.Response(503))), 0)
    with pytest.raises(PageRefused, match="robots"):
        broken.read(LIST)


def test_without_the_setting_no_page_is_read(settings: Settings) -> None:
    """It is off until the operator turns it on."""
    with pytest.raises(PageRefused, match="off"):
        http_lists(settings).read(LIST)


def test_with_the_setting_each_way_has_its_own_sites(settings: Settings) -> None:
    """The worker chooses only from its list, and an athlete never opens a private address."""
    lists = http_lists(settings.model_copy(update={"results_fetch": True}))
    with pytest.raises(PageRefused, match="site"):
        lists.read("https://example.org/x")
    with pytest.raises(PageRefused, match="site"):
        lists.read_given("https://stopandgo.net/x")
