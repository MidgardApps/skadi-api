"""What the answers of the runners say about the next season."""

from pydantic import TypeAdapter

from calendar_kit import make_facts
from kit import Town
from people import Json, Person
from season import choose
from sections import add, club, of_section, put
from skadi.social.again_routes import Review

_REVIEWS = TypeAdapter(list[Review])


def _reviews(person: Person, team: str, year: int = 2027) -> list[Review]:
    """Return the list for the next season."""
    return _REVIEWS.validate_json(person.call("GET", f"{team}/reviews?year={year}").content)


def _answer(person: Person, race: str, overall: int, again: int) -> None:
    """Run a race, and say what it was like."""
    person.call("PUT", f"{race}/results/me", {"distance_km": 9.0, "seconds": 3600})
    body: Json = {"overall": overall, "again": again}
    person.call("PUT", f"{race}/ratings/me", body, 204)


def _over(town: Town, team: str, *people: Person) -> dict[str, str]:
    """Let the first person choose three races, and wait until they are over."""
    day = town.world.now.date()
    paths = {
        name: choose(town, people[0], team, make_facts(name, day)).replace("season", "races")
        for name in ("Fraca", "Boa", "Calada")
    }
    town.pass_time(days=1)
    for person in people:
        person.sign_in()
    return paths


def test_the_most_wanted_race_comes_first(town: Town) -> None:
    """Admins see numbers and no names. A race without an answer is last."""
    ana, rui, eva = (town.person(name) for name in ("Ana", "Rui", "Eva"))
    team = town.team(ana, rui, eva)
    paths = _over(town, team, ana, rui, eva)
    _answer(ana, paths["Fraca"], 5, 0)
    _answer(rui, paths["Fraca"], 4, 1)
    for person, overall, again in ((ana, 3, 2), (rui, 3, 1), (eva, 4, 2)):
        _answer(person, paths["Boa"], overall, again)
    best, *others = _reviews(ana, team)
    assert [row.name for row in (best, *others)] == ["Boa", "Fraca", "Calada"]
    assert (best.runners, best.yes, best.maybe, best.no, best.average) == (3, 2, 1, 0, 3.33)
    assert (others[1].runners, others[1].average) == (0, None)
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
