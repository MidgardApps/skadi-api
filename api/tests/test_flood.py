"""The limit on all requests of one caller."""

import asyncio
import logging
from ipaddress import ip_network

import pytest
from starlette.responses import PlainTextResponse
from starlette.testclient import TestClient
from starlette.types import Message, Scope

from kit import Town
from skadi import flood
from skadi.app import create_app
from skadi.config import Settings
from skadi.flood import RequestLimit


class Clock:
    """Seconds that a test moves by hand."""

    now = 1000.0

    def __call__(self) -> float:
        """Return the time of the test."""
        return self.now


def _guarded(most: int, clock: Clock) -> TestClient:
    """An app behind the limit. The test client has the address of a listed proxy."""
    settings = Settings(
        requests_per_minute=most, trusted_proxy_networks=[ip_network("10.0.0.1/32")]
    )
    limited = RequestLimit(PlainTextResponse("ok"), settings, clock)
    return TestClient(limited, client=("10.0.0.1", 1))


def _ask(client: TestClient, caller: str) -> int:
    """Send one request of a caller and return the status."""
    return client.get("/", headers={"x-forwarded-for": caller}).status_code


def test_a_caller_above_the_limit_waits_for_the_rest_of_the_minute() -> None:
    """The window starts with the first request, and the reply names the seconds that are left."""
    clock = Clock()
    client = _guarded(2, clock)
    assert [_ask(client, "6.6.6.6") for _ in range(2)] == [200, 200]
    clock.now += 20.5
    refused = client.get("/", headers={"x-forwarded-for": "6.6.6.6"})
    assert refused.status_code == 429
    assert refused.json() == {
        "title": "Demasiados pedidos. Espera um pouco.",
        "status": 429,
        "code": "too_many_requests",
    }
    assert refused.headers["retry-after"] == "40"
    assert _ask(client, "7.7.7.7") == 200
    clock.now += 39.4
    assert _ask(client, "6.6.6.6") == 429
    clock.now += 0.1
    assert [_ask(client, "6.6.6.6") for _ in range(3)] == [200, 200, 429]


def test_one_line_is_logged_per_window(caplog: pytest.LogCaptureFixture) -> None:
    """A flood fills no log, and the line does not say who it was."""
    clock = Clock()
    client = _guarded(1, clock)
    with caplog.at_level(logging.INFO):
        for _ in range(5):
            _ask(client, "6.6.6.6")
    lines = [line.message for line in caplog.records if line.name == "skadi"]
    assert len(lines) == 1
    assert '"event": "requests_blocked", "kind": "requests"' in lines[0]
    assert "6.6.6.6" not in caplog.text


def test_the_memory_is_bounded(monkeypatch: pytest.MonkeyPatch) -> None:
    """With too many callers, the one that was quiet longest is forgotten."""
    monkeypatch.setattr(flood, "_MOST_CALLERS", 2)
    client = _guarded(1, Clock())
    assert [_ask(client, f"6.6.6.{last}") for last in (1, 2, 1, 3)] == [200, 200, 429, 200]
    assert _ask(client, "6.6.6.1") == 429
    assert _ask(client, "6.6.6.2") == 200


def test_zero_turns_the_limit_off() -> None:
    """A test stack asks more than people do."""
    client = _guarded(0, Clock())
    assert {_ask(client, "6.6.6.6") for _ in range(5)} == {200}


def test_only_http_is_counted() -> None:
    """The start of the server passes, and it has no address."""
    seen: list[str] = []

    async def inner(scope: Scope, _receive: object, _send: object) -> None:
        """Note what arrives."""
        seen.append(scope["type"])

    async def nothing() -> Message:
        """Receive nothing."""
        return {"type": "lifespan.startup"}

    async def drop(_message: Message) -> None:
        """Send nothing."""

    limited = RequestLimit(inner, Settings(requests_per_minute=1))
    for _ in range(2):
        asyncio.run(limited({"type": "lifespan"}, nothing, drop))
    assert seen == ["lifespan", "lifespan"]


def test_the_api_has_the_limit(town: Town) -> None:
    """The real app refuses too, with the headers of every other reply."""
    own = town.app.settings.model_copy(update={"requests_per_minute": 3})
    client = TestClient(create_app(own, town.app))
    replies = [client.get("/api/v1/health") for _ in range(4)]
    assert [reply.status_code for reply in replies] == [200, 200, 200, 429]
    assert replies[3].headers["cache-control"] == "no-store"
