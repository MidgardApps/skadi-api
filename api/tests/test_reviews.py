"""Whether people would come back to a race, and what follows for the next season."""

from kit import Town
from league import past_race
from people import Json, Person
from season import calendar
from skadi.notices.routes import NoticePage
from skadi.social.rating_routes import Ratings


def _due(person: Person, team: str) -> list[bool]:
    """Tell for each race of the season whether the app asks the person."""
    return [card.review_due for card in calendar(person, team)]


def _notices(person: Person) -> list[str]:
    """Return what kinds of notices somebody has."""
    return [item.kind for item in person.get("/me/notices", NoticePage).items]


def test_who_ran_is_asked_once(town: Town) -> None:
    """Nobody else is, and nobody else may answer."""
    ana, rui, eva = (town.person(name) for name in ("Ana", "Rui", "Eva"))
    team = town.team(ana, rui, eva)
    race = past_race(town, team, ana, rui)
    for person in (ana, rui, eva):
        person.sign_in()
    assert [_due(person, team) for person in (ana, rui, eva)] == [[False], [True], [False]]
    town.work()
    town.pass_time(hours=2)
    town.work()
    assert [_notices(person).count("review_due") for person in (rui, eva)] == [1, 0]
    path = f"{team}/races/{race}/ratings/me"
    assert eva.refused("PUT", path, {"overall": 5, "again": 2}, 409) == "not_a_runner"


def test_the_question_stays_until_the_answer(town: Town) -> None:
    """The answer needs a rating. An old rating asks only for the vote, and a new one keeps it."""
    ana, rui = town.person("Ana"), town.person("Rui")
    team = town.team(ana, rui)
    ratings = f"{team}/races/{past_race(town, team, ana, rui)}/ratings"
    rui.sign_in()
    rui.call("PUT", f"{ratings}/me", {"again": 2}, 422)
    for body, due in (({"overall": 4}, True), ({"overall": 4, "again": 1}, False)):
        rui.call("PUT", f"{ratings}/me", dict(body), 204)
        assert _due(rui, team) == [due]
    rui.call("PUT", f"{ratings}/me", {"overall": 3}, 204)
    assert [(row.overall, row.again) for row in rui.get(ratings, Ratings).items] == [(3, 1)]


def test_a_result_says_who_ran(town: Town) -> None:
    """Also for a race without enrollment. Somebody who did not start is not asked."""
    ana, rui = town.person("Ana"), town.person("Rui")
    team = town.team(ana, rui)
    race = past_race(town, team, ana, rui)
    for person in (ana, rui):
        person.sign_in()
    own = f"{team}/races/{race}/results/me"
    away: Json = {"distance_km": 12.0, "outcome": "dns"}
    rui.call("PUT", own, away)
    ana.call("PUT", own, {"distance_km": 12.0, "seconds": 4200})
    assert [_due(person, team) for person in (ana, rui)] == [[True], [False]]
    rating = f"{team}/races/{race}/ratings/me"
    assert rui.refused("PUT", rating, {"overall": 1}, 409) == "not_a_runner"
