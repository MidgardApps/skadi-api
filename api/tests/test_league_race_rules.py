"""Which file fits which race, and who decides about it."""

from datetime import date

import pytest
from pydantic import TypeAdapter

from calendar_kit import make_distance, make_facts
from kit import Town
from league import league, past_race, raced, runs
from people import Json, Person
from sections import add, ident, put
from skadi.catalog.facts import Facts
from skadi.league.views import RaceRunView

_RUNS = TypeAdapter(list[RaceRunView])
DAY = "2027-01-13"


def _tenk(name: str = "Corrida da Vila") -> Facts:
    """Return a road race of 10 kilometres."""
    race = make_facts(name, date(2027, 1, 13))
    return race.model_copy(
        update={"event_type": "road", "distances": [make_distance(10, "10K", 0)]}
    )


def _courses(person: Person, team: str, race: object) -> list[RaceRunView]:
    """Return the maps of a race."""
    return _RUNS.validate_json(person.call("GET", f"{team}/league/races/{race}/runs").content)


@pytest.mark.parametrize(
    "change",
    [
        {"day": "2027-01-12"},
        {"day": "2027-01-15"},
        {"distance_m": 20000, "seconds": 9000},
        {"track": [[41.15, -8.6], [41.16, -8.6]]},
    ],
)
def test_the_file_of_another_run_is_refused(town: Town, change: dict[str, object]) -> None:
    """The day, the length, and the place have to fit."""
    team, (ana,) = league(town, "Ana")
    race = past_race(town, team, ana, ana)
    town.pass_time(days=3)
    body = {**raced(DAY, 12, 5000), **change}
    reply = ana.put_json(f"{team}/league/races/{race}/me", body, 422)
    assert b"another_race" in reply


def test_a_race_needs_an_enrollment(town: Town) -> None:
    """Being in the team is not enough."""
    team, (ana, rui) = league(town, "Ana", "Rui")
    race = past_race(town, team, ana, ana)
    reply = rui.put_json(f"{team}/league/races/{race}/me", raced(DAY, 12, 5000), 409)
    assert b"not_enrolled" in reply


def test_a_race_without_a_place_or_a_length(town: Town) -> None:
    """The day alone decides, and the watch says how long it was."""
    team, (ana,) = league(town, "Ana")
    empty = {"latitude": None, "longitude": None, "event_type": "obstacle"}
    race = past_race(town, team, ana, ana, facts=_tenk().model_copy(update=empty))
    ana.put_json(f"{team}/league/races/{race}/me", raced("2027-01-14", 10, 2700), 200)
    assert runs(ana, team)[0].surface == "other"


def test_the_admin_of_a_section_decides_about_its_races(town: Town) -> None:
    """A training belongs to no section, so only an admin of the team hides it."""
    team, (ana, rui, eva) = league(town, "Ana", "Rui", "Eva")
    trail = add(ana, team, "Trail")
    put(ana, trail, rui, "admin")
    race = past_race(town, team, ana, eva)
    eva.put_json(f"{team}/league/races/{race}/me", raced(DAY, 12, 5000), 200)
    hidden = f"{team}/league/runs/{runs(eva, team)[0].id}/hidden"
    why: Json = {"reason": "Não é desta prova."}
    assert rui.refused("PUT", hidden, why) == "admin_only"
    ana.call("PUT", f"{team}/season/{race}", {"section_id": ident(trail)})
    rui.call("PUT", hidden, why, 204)
