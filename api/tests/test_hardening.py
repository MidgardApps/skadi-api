"""Limits that a stranger can reach: body size, mail login, push targets, and session age."""

import asyncio
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from starlette.types import Message, Receive, Scope, Send

from jsonkit import code
from kit import Town
from people import Json
from skadi.config import Settings, validate_settings
from skadi.middleware import BodyLimit

SECRET = SecretStr("s" * 32)


def test_a_big_body_is_refused_before_it_is_read(town: Town) -> None:
    """The size is in the header, or it is counted while a stream arrives (APP-HTTP-001)."""
    client = TestClient(town.http_app, base_url="https://testserver")
    big = b"x" * (5 * 1024 * 1024)
    reply = client.post("/api/v1/auth/login", content=big, headers={"content-type": "text/plain"})
    assert (reply.status_code, code(reply)) == (413, "too_large")

    def stream() -> Iterator[bytes]:
        for _ in range(5):
            yield b"x" * (1024 * 1024)

    reply = client.post("/api/v1/auth/login", content=stream())
    assert (reply.status_code, code(reply)) == (413, "too_large")
    small: Json = {"email": "a@example.org", "password": "x"}
    assert client.post("/api/v1/auth/login", json=small).status_code == 401


def _settings(user: str, tls: bool) -> Settings:
    """Build settings with a mail user and a TLS choice."""
    return Settings(
        session_secret=SECRET,
        audit_secret=SECRET,
        public_url="https://testserver",
        smtp_user=user,
        smtp_tls=tls,
    )


def test_mail_credentials_are_not_sent_without_tls() -> None:
    """A login on a plain connection would send the password in the open (PY-SEC-009)."""
    plain = _settings(user="skadi", tls=False)
    with pytest.raises(SystemExit, match="SMTP_USER"):
        validate_settings(plain)
    validate_settings(_settings(user="", tls=False))
    validate_settings(_settings(user="skadi", tls=True))


def test_a_length_that_is_no_number_is_not_read() -> None:
    """A superscript is a digit for `isdigit`, and `int` cannot read it. The body still counts."""
    seen: list[str] = []

    async def app(scope: Scope, _receive: Receive, _send: Send) -> None:
        """Note that the request arrived."""
        seen.append(scope["path"])

    async def receive() -> Message:
        """Send an empty body."""
        return {"type": "http.request"}

    async def send(_message: Message) -> None:
        """Drop the reply."""

    scope: Scope = {"type": "http", "path": "/", "headers": [(b"content-length", b"\xb2")]}
    asyncio.run(BodyLimit(app)(scope, receive, send))
    assert seen == ["/"]


def test_a_slash_too_many_is_an_unknown_page(town: Town) -> None:
    """A redirect would name http, because the visitor's HTTPS ends before the proxy."""
    reply = town.visitor().http.get("/api/v1/health/", follow_redirects=False)
    assert reply.status_code == 404
