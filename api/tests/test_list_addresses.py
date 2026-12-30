"""The worker connects only to the public internet."""

import httpx
import pytest

from skadi.lists.addresses import PublicOnly, is_public, look_up
from skadi.lists.pages import PageRefused, Pages, is_open

PUBLIC = "93.184.216.34"


@pytest.mark.parametrize(
    ("address", "public"),
    [
        (PUBLIC, True),
        ("2606:2800:220:1::1", True),
        ("127.0.0.1", False),
        ("10.0.0.5", False),
        ("192.168.1.254", False),
        ("172.16.0.1", False),
        ("169.254.169.254", False),
        ("100.64.0.1", False),
        ("0.0.0.0", False),
        ("224.0.0.1", False),
        ("::1", False),
        ("fd00::1", False),
        ("fe80::1", False),
        ("ff0e::1", False),
        ("::ffff:127.0.0.1", False),
    ],
)
def test_what_is_public(address: str, *, public: bool) -> None:
    """The metadata address of a cloud and the home network are not."""
    assert is_public(address) is public


def _client(names: dict[str, list[str]], seen: list[httpx.Request]) -> httpx.Client:
    """Return a client whose names lead where a test says."""

    def reply(request: httpx.Request) -> httpx.Response:
        """Answer robots.txt, a redirect, or a page."""
        seen.append(request)
        if request.url.path == "/away":
            return httpx.Response(302, headers={"location": "https://inside.example.org/x"})
        return httpx.Response(404 if request.url.path == "/robots.txt" else 200, text="olá")

    def ask(host: str) -> list[str]:
        """Answer like a name server."""
        if host not in names:
            raise OSError("unknown")
        return names[host]

    return httpx.Client(transport=PublicOnly(httpx.MockTransport(reply), ask))


def test_the_checked_address_gets_the_request() -> None:
    """The name is asked once, and the certificate still has to be for the name."""
    seen: list[httpx.Request] = []
    with _client({"example.org": [PUBLIC, "2606:2800:220:1::1"]}, seen) as client:
        assert client.get("https://example.org/x?y=1").text == "olá"
    (sent,) = seen
    assert str(sent.url) == f"https://{PUBLIC}/x?y=1"
    assert sent.headers["host"] == "example.org"
    assert sent.extensions["sni_hostname"] == "example.org"


@pytest.mark.parametrize("found", [["10.0.0.5"], [PUBLIC, "127.0.0.1"], []])
def test_a_private_address_gets_nothing(found: list[str]) -> None:
    """One private address among public ones is enough to refuse."""
    seen: list[httpx.Request] = []
    with _client({"example.org": found}, seen) as client:
        with pytest.raises(httpx.ConnectError, match="not a public address"):
            client.get("https://example.org/")
        with pytest.raises(httpx.ConnectError, match="unknown host"):
            client.get("https://other.example.org/")
    assert not seen


def test_a_redirect_into_a_private_network_ends_there() -> None:
    """Each step is checked, not only the address that the athlete gave."""
    seen: list[httpx.Request] = []
    names = {"example.org": [PUBLIC], "inside.example.org": ["192.168.1.10"]}
    pages = Pages(_client(names, seen), pause=0, may_read=is_open)
    with pytest.raises(PageRefused, match="ConnectError"):
        pages.read("https://example.org/away")
    assert {request.url.host for request in seen} == {PUBLIC}


def test_a_name_of_this_machine_is_private() -> None:
    """The real look-up needs no network for it."""
    found = look_up("localhost")
    assert found and not any(map(is_public, found))
