"""The page with the own result, which an athlete gives."""

import pytest

from given_page import BODY, PAGE, Given
from list_kit import clock, record_list, runner, table
from skadi.lists.pages import PageRefused
from skadi.results.models import ResultPage


def test_the_own_row_waits_for_a_yes(given: Given) -> None:
    """Only the row of the athlete is kept, with the address as its link."""
    given.content = record_list(1, 60)
    given.race.name(given.race.rui, runner(7))
    assert given.race.rui.call("GET", given.path).content == b"null"
    asked = given.ask()
    assert (asked.address, asked.state, asked.asked_at) == (PAGE, "waiting", given.town.world.now)
    given.town.work()
    assert given.state() == "found"
    assert given.opened == [PAGE]
    (own,) = given.race.results()
    assert (own.seconds, own.overall_rank, own.confirmed) == (2449, 7, False)
    assert (own.distance_name, own.distance_km, own.link) == ("Longo", 21.1, PAGE)
    assert given.race.told(given.race.rui) == ["result_match"]
    assert given.race.rui.refused("PUT", given.path, BODY, 409) == "has_result"


def test_a_name_for_this_page_only(given: Given) -> None:
    """It counts instead of the names of the profile, and is forgotten after the reading."""
    given.content = record_list(1, 60)
    assert given.race.rui.refused("PUT", given.path, BODY, 422) == "name_needed"
    given.ask(name=runner(9))
    given.town.work()
    own = given.own()
    assert own is not None and own.overall_rank == 9
    with given.town.app.sessions() as db:
        (row,) = db.query(ResultPage).all()
        assert (row.name, row.state) == (None, "found")


@pytest.mark.parametrize(
    ("content", "refusal", "state"),
    [
        (record_list(1, 5), None, "not_found"),
        ("<p>Olá</p>", None, "unreadable"),
        (table(["#", "Quem", "T"], [["1", runner(7), clock(7)]] * 3), None, "unreadable"),
        # Nobody runs a race in seven seconds.
        (table(["Pos", "Nome", "Tempo"], [["1", runner(7), "0:07"]] * 5), None, "unreadable"),
        ("", PageRefused("robots", final=True), "refused"),
        ("", PageRefused("404"), "unreachable"),
    ],
)
def test_every_other_end_has_a_reason(
    given: Given, content: str, refusal: PageRefused | None, state: str
) -> None:
    """Then the athlete types the result, or gives another page."""
    given.content, given.refusal = content, refusal
    given.ask(name=runner(7))
    given.town.work()
    assert (given.state(), given.own()) == (state, None)
    assert given.race.told(given.race.rui) == []
    given.ask(name=runner(7))
    assert given.state() == "waiting"


def test_a_page_is_forgotten_after_two_weeks(given: Given) -> None:
    """The result keeps its link."""
    given.content = record_list(1, 60)
    given.ask(name=runner(7))
    given.town.work()
    given.town.pass_time(days=15)
    given.town.work()
    given.race.rui.sign_in()
    assert given.race.rui.call("GET", given.path).content == b"null"
    own = given.race.rui.call("GET", f"{given.race.path}/results").text
    assert PAGE in own
