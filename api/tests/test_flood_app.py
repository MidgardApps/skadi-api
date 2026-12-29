"""Where the limit on all requests sits in the application."""

import asyncio

from fastapi.testclient import TestClient
from starlette.types import Message, Scope

from kit import Town
from skadi.app import create_app
from skadi.config import Settings
from skadi.flood import RequestLimit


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
