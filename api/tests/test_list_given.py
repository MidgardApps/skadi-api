"""Which pages an athlete may give."""

import httpx
import pytest

from skadi.lists.pages import PageRefused, Pages, is_open


@pytest.mark.parametrize(
    ("address", "may"),
    [
        ("https://resultados.example.org/x", True),
        ("http://example.org/x", True),
        ("https://stopandgo.net/x", False),
        ("https://www.stopandgo.net./x", False),
        ("https://a.b.racefinder.pt/x", False),
        ("https://notstopandgo.net/x", True),
        ("https://intranet/x", False),
        ("https://example.org:8443/x", False),
        ("ftp://example.org/x", False),
        ("", False),
    ],
)
def test_which_pages_an_athlete_may_give(address: str, *, may: bool) -> None:
    """Sites whose terms forbid it stay closed, with every name below them."""
    assert is_open(address) is may


def test_a_reserved_page_is_not_read() -> None:
    """A site can say in a header that nobody may use its text and data."""

    def reply(request: httpx.Request) -> httpx.Response:
        """Reserve the rights."""
        if request.url.path == "/robots.txt":
            return httpx.Response(404)
        return httpx.Response(200, text="olá", headers={"tdm-reservation": "1"})

    client = httpx.Client(transport=httpx.MockTransport(reply))
    with pytest.raises(PageRefused, match="reserved") as caught:
        Pages(client, pause=0, may_read=is_open).read("https://example.org/x")
    assert caught.value.final
