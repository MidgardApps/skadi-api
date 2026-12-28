"""Where a push goes, and what one bad browser does to the others."""

import pytest

from kit import Town
from people import Json
from skadi.notices import push as pushing
from skadi.notices.settings_routes import ChannelsView

ADDRESS = "https://fcm.googleapis.com/fcm/send/abc"


def test_a_push_goes_only_to_a_public_address() -> None:
    """The name is resolved first, and an address that is not public is refused (PY-SEC-008)."""
    seen: list[str] = []

    def resolve(_host: str) -> list[str]:
        return seen or ["127.0.0.1"]

    send = pushing.http_push(resolve=resolve)
    assert send(ADDRESS, "vapid t=x, k=y") == pushing.REFUSED
    for private in ("10.1.2.3", "169.254.169.254", "::1", "fd00::1"):
        seen[:] = [private]
        assert send(ADDRESS, "vapid t=x, k=y") == pushing.REFUSED
    seen[:] = ["8.8.8.8", "10.0.0.1"]
    assert send(ADDRESS, "vapid t=x, k=y") == pushing.REFUSED


def test_a_push_does_not_read_the_reply_body(address: str) -> None:
    """Only the status counts, so a large reply costs nothing."""
    send = pushing.http_push(resolve=lambda _host: ["127.0.0.1"], public_only=False)
    assert send(address + "huge", "vapid t=x, k=y") == 501


def test_a_push_tries_every_address(address: str) -> None:
    """An address that nobody answers on does not end the push."""
    # 127.0.0.2 has no server on this port.
    send = pushing.http_push(resolve=lambda _host: ["127.0.0.2", "127.0.0.1"], public_only=False)
    assert send(address + "huge", "vapid t=x, k=y") == 501


def test_addresses_of_the_old_family_come_first(monkeypatch: pytest.MonkeyPatch) -> None:
    """A container often has no route for IPv6."""
    found = [(0, 0, 0, "", (item, 443)) for item in ("2600::1", "34.1.2.3", "2600::1")]
    monkeypatch.setattr("socket.getaddrinfo", lambda *_args, **_more: found)
    seen: list[str] = []

    def private(item: str) -> _Private:
        seen.append(item)
        return _Private()

    monkeypatch.setattr(pushing, "ip_address", private)
    assert pushing.http_push()(ADDRESS, "vapid t=x, k=y") == pushing.REFUSED
    assert seen == ["34.1.2.3"]


class _Private:
    """An address that is not public."""

    is_global = False


def test_a_person_has_ten_browsers_at_most(town: Town) -> None:
    """An address that is there already can come again, also from another account."""
    ana, rui = town.person("Ana"), town.person("Rui")
    for number in range(10):
        ana.call("POST", "/me/notices/browsers", {"address": f"{ADDRESS}{number}"}, 204)
    ana.call("POST", "/me/notices/browsers", {"address": f"{ADDRESS}0"}, 204)
    more: Json = {"address": f"{ADDRESS}more"}
    assert ana.refused("POST", "/me/notices/browsers", more, 409) == "too_many_browsers"
    rui.call("POST", "/me/notices/browsers", {"address": f"{ADDRESS}0"}, 204)
    ana.call("POST", "/me/notices/browsers", more, 204)
    assert rui.get("/me/notices/settings", ChannelsView).browsers == 1
