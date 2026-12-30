"""A value that no column can hold is refused, and never ends in an internal error.

The attack test of 2026-12-29 got one with `GET /me/audit?after=9223372036854775808`, and with a NUL
character in the address of an invitation.
"""

import logging

import pytest

from jsonkit import doc
from kit import Town
from people import Json, plain
from skadi.history.lines import PastRaceBody


def test_a_number_that_no_column_can_hold_is_an_invalid_request(town: Town) -> None:
    """The largest one that fits works."""
    ana = town.person("Ana")
    assert ana.refused("GET", f"/me/audit?after={1 << 63}", status=422) == "invalid_request"
    ana.call("GET", f"/me/audit?after={(1 << 31) - 1}")


def test_an_address_with_a_control_character_is_an_invalid_request(town: Town) -> None:
    """It would go into a mail."""
    ana = town.person("Ana")
    team = town.team(ana)
    for sign in ("\0", "\x01", "\x7f"):
        invited: Json = {"email": f"rui{sign}@example.org"}
        assert ana.refused("POST", f"{team}/invitations", invited, 422) == "invalid_request"


def test_a_text_that_no_column_can_hold_is_an_invalid_request(
    town: Town, caplog: pytest.LogCaptureFixture
) -> None:
    """PostgreSQL holds no NUL character. Nothing is stored, and the log does not repeat the text."""
    ana = town.person("Ana")
    path = f"{town.team(ana)}/history"
    past = PastRaceBody(year=2025, name="Trail", athletes=3, notes="secret\0")
    # An earlier test may have turned the log on, and then the steps above are in it.
    caplog.clear()
    with caplog.at_level(logging.DEBUG):
        reply = ana.http.request(
            "POST",
            f"/api/v1{path}",
            json={"rows": [plain(past)]},
            headers={"x-csrf-token": ana.csrf},
        )
    assert (reply.status_code, doc(reply)["code"]) == (422, "invalid_request")
    assert ana.call("GET", path).content == b"[]"
    said = [record.getMessage() for record in caplog.records if record.name == "skadi"]
    assert len(said) == 1
    assert "unstorable_value" in said[0]
    assert "secret" not in caplog.text
