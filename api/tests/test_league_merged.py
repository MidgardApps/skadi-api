"""Runs follow a race that the calendar joined with another one."""

from datetime import date
from uuid import UUID

from pydantic import TypeAdapter

from calendar_kit import make_facts
from kit import Town
from league import enroll, league, past_race, raced
from merge_kit import races as all_races
from merge_kit import source_of
from people import Person
from skadi.league.views import RaceRunView

_RUNS = TypeAdapter(list[RaceRunView])
DAY = "2027-01-13"


def _courses(person: Person, team: str, race: UUID) -> list[tuple[str, int]]:
    """Return who brought a map of a race, and how long it is."""
    reply = person.call("GET", f"{team}/league/races/{race}/runs")
    return [(row.alias, row.distance_m) for row in _RUNS.validate_json(reply.content)]


def test_a_run_follows_a_merged_race(town: Town) -> None:
    """The race of the team survives under the new event, with its runs."""
    team, (ana,) = league(town, "Ana")
    race = past_race(town, team, ana, ana)
    ana.put_json(f"{team}/league/races/{race}/me", raced(DAY, 12, 5000), 200)
    (row,) = all_races(town)
    assert row.source_id is not None
    calendar = town.world.calendar
    keep = calendar.put(make_facts(start=date(2027, 1, 13)), town.world.now)
    calendar.merge(row.source_id, keep, town.world.now)
    town.sync()
    assert _courses(ana, team, race) == [("Ana", 12000)]


def test_one_run_of_each_athlete_survives(town: Town) -> None:
    """The run of the kept race wins. A run that only the old race has moves."""
    team, (ana, rui) = league(town, "Ana", "Rui")
    day = date(2027, 1, 13)
    gone = enroll(town, team, make_facts("Trail da Serra", day), ana, ana, rui)
    kept = enroll(town, team, make_facts("Trail da Serra 2", day), ana, ana)
    town.pass_time(days=4)
    for person, race, km in ((ana, gone, 11.5), (rui, gone, 12), (ana, kept, 12.5)):
        person.put_json(f"{team}/league/races/{race}/me", raced(DAY, km, 5000), 200)
    old, new = source_of(town, gone), source_of(town, kept)
    town.world.calendar.merge(old, new, town.world.now)
    town.sync()
    assert _courses(ana, team, kept) == [("Ana", 12500), ("Rui", 12000)]
