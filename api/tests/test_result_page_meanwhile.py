"""What happens while the worker reads a page."""

from given_page import PAGE, Given
from list_kit import record_list, runner
from people import Json


def test_nobody_waits_longer_than_an_hour(given: Given) -> None:
    """The worker may be off."""
    given.ask(name=runner(7))
    given.town.pass_time(minutes=60)
    assert given.state() == "waiting"
    given.town.pass_time(minutes=1)
    assert given.state() == "unreachable"


def test_a_result_typed_meanwhile_stays(given: Given) -> None:
    """The page takes some seconds."""
    given.content = record_list(1, 60)

    def enter() -> None:
        """Type the result in the app."""
        body: Json = {"distance_km": 21.1, "seconds": 5000}
        given.race.rui.call("PUT", f"{given.race.path}/results/me", body)

    given.meanwhile = enter
    given.ask(name=runner(7))
    given.town.work()
    own = given.own()
    assert own is not None and (own.seconds, own.link) == (5000, None)


def test_another_page_given_meanwhile_counts(given: Given) -> None:
    """What the first page says is dropped."""
    given.content = record_list(1, 60)
    other = PAGE.replace("7", "8")

    def again() -> None:
        """Give another page once."""
        given.meanwhile = lambda: None
        given.ask(name=runner(8), address=other)

    given.meanwhile = again
    given.ask(name=runner(7))
    given.town.work()
    own = given.own()
    assert own is not None and (own.overall_rank, own.link) == (8, other)
    assert given.opened == [PAGE, other]


def test_who_left_the_team_gets_nothing(given: Given) -> None:
    """The page goes with the membership."""
    given.content = record_list(1, 60)
    given.ask(name=runner(7))
    rui = given.race.rui
    rui.call("DELETE", f"{given.race.team}/members/{rui.id}", None, 204)
    given.town.work()
    assert given.opened is None
    assert given.race.results() == []
