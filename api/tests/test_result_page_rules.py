"""Who may give a page, and which one."""

import pytest

from given_page import BODY, Given
from kit import Town
from list_kit import runner
from list_race import ListRace
from people import Json


@pytest.mark.parametrize(
    "address",
    [
        "https://stopandgo.net/x",
        "https://www.acorrer.pt/x",
        "https://localhost/x",
        "https://ana@example.org/x",
        "https://example.org:8443/x",
    ],
)
def test_some_sites_are_not_asked(given: Given, address: str) -> None:
    """Their rules forbid it, or the address is not a plain public one."""
    body: Json = {**BODY, "address": address}
    assert given.race.rui.refused("PUT", given.path, body, 422) in {
        "site_refused",
        "invalid_request",
    }


def test_the_limits_of_the_route(given: Given) -> None:
    """Only in the team, and ten times in a day."""
    given.race.name(given.race.rui, runner(7))
    for _ in range(10):
        given.ask()
    assert given.race.rui.refused("PUT", given.path, BODY, 429) == "too_many_attempts"
    stranger = given.town.person("Zoe")
    assert stranger.refused("PUT", given.path, BODY, 404) == "not_found"


def test_a_server_that_reads_no_pages_says_so(given: Given, town: Town) -> None:
    """The setting is off by default."""
    rui = town.visitor()
    rui.email = given.race.rui.email
    rui.sign_in()
    assert rui.refused("PUT", given.path, BODY, 409) == "pages_off"


def test_a_race_that_is_not_over(listed: ListRace) -> None:
    """There is no result yet."""
    path = f"{listed.path}/results/me/page"
    assert listed.rui.refused("PUT", path, BODY, 409) == "not_over"
