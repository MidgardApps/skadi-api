"""Runs in races: who, where, and when, and which time counts."""

from datetime import date

from pydantic import TypeAdapter

from calendar_kit import make_distance, make_facts
from kit import Town
from league import TRACK, boards, league, past_race, raced, runs
from people import Json, Person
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


def test_a_race_brings_its_map_and_counts_with_its_result(town: Town) -> None:
    """The official length and time win over the watch, and trainings have boards of their own."""
    team, (ana, rui) = league(town, "Ana", "Rui")
    race = past_race(town, team, ana, ana, rui, facts=_tenk())
    path = f"{team}/league/races/{race}/me"
    ana.put_json(path, raced(DAY, 10.2, 2700), 200)
    rui.put_json(path, raced(DAY, 9.9, 2710), 200)
    assert boards(ana, team, "kind=race")["fastest_10k"] == [(1, "Ana", 2700), (2, "Rui", 2710)]
    result: Json = {"distance_km": 10, "seconds": 2690}
    rui.call("PUT", f"{team}/races/{race}/results/me", result)
    found = boards(ana, team, "kind=race&year=2027")
    assert found["fastest_10k"] == [(1, "Rui", 2690), (2, "Ana", 2700)]
    assert found["distance"] == [(1, "Ana", 10000), (1, "Rui", 10000)]
    assert boards(ana, team) == {}
    seen = _courses(rui, team, race)
    assert [(run.alias, run.distance_m) for run in seen] == [("Ana", 10200), ("Rui", 9900)]
    assert [list(point) for point in seen[0].track] == TRACK
    assert runs(ana, team)[0].race_name == "Corrida da Vila"


def test_a_second_file_replaces_the_first_and_stays_hidden(town: Town) -> None:
    """Sending the race again is no way around an admin."""
    team, (ana, rui) = league(town, "Ana", "Rui")
    race = past_race(town, team, ana, rui)
    path = f"{team}/league/races/{race}/me"
    rui.put_json(path, raced(DAY, 12, 5000), 200)
    (run,) = runs(rui, team)
    assert run.surface == "trail"
    ana.call("PUT", f"{team}/league/runs/{run.id}/hidden", {"reason": "Mapa errado."}, 204)
    rui.put_json(path, raced(DAY, 12.1, 4900), 200)
    (again,) = runs(rui, team)
    assert (again.id, again.seconds, again.hidden_reason) == (run.id, 4900, "Mapa errado.")
    assert _courses(ana, team, race) == []
