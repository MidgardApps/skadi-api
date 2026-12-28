"""The HTTP client of the calendar."""

import pytest
from pydantic import SecretStr

from server import Answers
from skadi.catalog import client as source
from skadi.config import Settings


def test_reads_and_refuses(address: str) -> None:
    """Every failure has the same type, so a job is repeated."""
    fetch = source.http_fetch(Settings(scraper_api_base_url=address))
    assert fetch("/events", {"limit": "1"}) == b"/api/v1/events?limit=1"
    with pytest.raises(source.SourceMissing):
        fetch("/missing", {})
    with pytest.raises(source.SourceRefused):
        fetch("/refused", {})
    for path in ("/broken", "/huge"):
        with pytest.raises(source.SourceDown):
            fetch(path, {})


def test_an_unreachable_calendar() -> None:
    """A refused connection is a calendar that is down."""
    fetch = source.http_fetch(Settings(scraper_api_base_url="http://127.0.0.1:9"))
    with pytest.raises(source.SourceDown):
        fetch("/events", {})


def test_the_token_goes_with_every_request(address: str) -> None:
    """Only when the operator set one."""
    source.http_fetch(Settings(scraper_api_base_url=address))("/events", {})
    assert "authorization" not in Answers.seen
    token = SecretStr("a-token")
    source.http_fetch(Settings(scraper_api_base_url=address, scraper_api_token=token))(
        "/events", {}
    )
    assert Answers.seen["authorization"] == "Bearer a-token"
