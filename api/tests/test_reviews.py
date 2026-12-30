"""Whether people would come back to a race, and what follows for the next season."""

from pydantic import TypeAdapter

from calendar_kit import make_facts
from kit import Town
from league import past_race
from people import Json, Person
from season import calendar, choose
from sections import add, club, of_section, put
from skadi.notices.routes import NoticePage
from skadi.social.again_routes import Review
from skadi.social.rating_routes import Ratings

_REVIEWS = TypeAdapter(list[Review])


def _reviews(person: Person, team: str, year: int = 2027) -> list[Review]:
    """Return the list for the next season."""
    return _REVIEWS.validate_json(person.call("GET", f"{team}/reviews?year={year}").content)


def _due(person: Person, team: str) -> list[bool]:
    """Tell for each race of the season whether the app asks the person."""
    return [card.review_due for card in calendar(person, team)]


def test_who_ran_is_asked_once(town: Town) -> None:
    """In the app, until the answer is there. An old rating asks only for the vote."""
    ana, rui, eva = (town.person(name) for name in ("Ana", "Rui", "Eva"))
    team = town.team(ana, rui, eva)
    race = past_race(town, team, ana, rui)
    for person in (ana, rui, eva):
        person.sign_in()
    assert [_due(person, team) for person in (ana, rui, eva)] == [[False], [True], [False]]
    town.work()
    town.pass_time(hours=2)
    town.work()
    kinds = [item.kind for item in rui.get("/me/notices", NoticePage).items]
    assert kinds.count("review_due") == 1
    assert "review_due" not in [item.kind for item in eva.get("/me/notices", NoticePage).items]
    mine = f"{team}/races/{race}/ratings"
    assert eva.refused("PUT", f"{mine}/me", {"overall": 5, "again": 2}, 409) == "not_a_runner"
    rui.call("PUT", f"{mine}/me", {"again": 2}, 422)
    rui.call("PUT", f"{mine}/me", {"overall": 4}, 204)
    assert _due(rui, team) == [True]
    rui.call("PUT", f"{mine}/me", {"overall": 4, "again": 1}, 204)
    assert _due(rui, team) == [False]
    rui.call("PUT", f"{mine}/me", {"overall": 3}, 204)
    assert [(row.overall, row.again) for row in rui.get(mine, Ratings).items] == [(3, 1)]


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


def test_the_most_wanted_race_comes_first(town: Town) -> None:
    """Admins see numbers and no names. A race without an answer is last."""
    ana, rui, eva = (town.person(name) for name in ("Ana", "Rui", "Eva"))
    team = town.team(ana, rui, eva)
    names = ("Fraca", "Boa", "Calada")
    day = town.world.now.date()
    paths = {
        name: choose(town, ana, team, make_facts(name, day)).replace("season", "races")
        for name in names
    }
    town.pass_time(days=1)
    for person in (ana, rui, eva):
        person.sign_in()
    answers = {"Fraca": ((ana, 5, 0), (rui, 4, 1)), "Boa": ((ana, 3, 2), (rui, 3, 1), (eva, 4, 2))}
    for name, given in answers.items():
        for person, overall, again in given:
            person.call("PUT", f"{paths[name]}/results/me", {"distance_km": 9.0, "seconds": 3600})
            body: Json = {"overall": overall, "again": again}
            person.call("PUT", f"{paths[name]}/ratings/me", body, 204)
    found = _reviews(ana, team)
    assert [row.name for row in found] == ["Boa", "Fraca", "Calada"]
    best = found[0]
    assert (best.runners, best.yes, best.maybe, best.no, best.average) == (3, 2, 1, 0, 3.33)
    assert (found[2].runners, found[2].average) == (0, None)
    assert _reviews(ana, team, 2026) == []
    assert rui.refused("GET", f"{team}/reviews?year=2027") == "admin_only"


def test_an_admin_of_a_section_sees_its_races_and_the_common_ones(town: Town) -> None:
    """Not those of another section."""
    ana, rui, _, team, trail = club(town)
    road = add(ana, team, "Estrada", "road")
    put(ana, road, ana)
    day = town.world.now.date()
    for name, section in (("Nossa", trail), ("Deles", road), ("Comum", None)):
        choose(town, ana, team, make_facts(name, day), of_section(section))
    town.pass_time(days=1)
    for person in (ana, rui):
        person.sign_in()
    assert {row.name for row in _reviews(rui, team)} == {"Nossa", "Comum"}
    assert len(_reviews(ana, team)) == 3
