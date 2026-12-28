"""Steps that the tests of the league share."""

from datetime import timedelta
from uuid import UUID

from pydantic import TypeAdapter

from calendar_kit import make_facts
from kit import Town
from people import Json, Person
from season import choose, join, rows
from skadi.catalog.facts import Facts
from skadi.league.ranking import Board
from skadi.league.views import RunView

_BOARDS = TypeAdapter(list[Board])
_RUNS = TypeAdapter(list[RunView])

JOIN: Json = {"consent_version": 1}
# From Sintra towards the sea.
TRACK = [[38.8, -9.38], [38.81, -9.4], [38.8, -9.42]]


def league(town: Town, *names: str) -> tuple[str, list[Person]]:
    """Return a team whose members are all in the league. The first one is its admin."""
    people = [town.person(name) for name in names]
    team = town.team(*people)
    for person in people:
        person.call("PUT", f"{team}/league/me", JOIN, 204)
    return team, people


def training(day: str = "2027-01-09", km: float = 12.0, **change: int | str) -> Json:
    """Return a training at 5 minutes for each kilometre."""
    body: Json = {
        "day": day,
        "surface": "road",
        "distance_m": round(km * 1000),
        "climb_m": 100,
        "seconds": round(km * 300),
        "best_1k": 280,
    }
    return {**body, **change}


def bring(person: Person, team: str, body: Json) -> RunView:
    """Add a training."""
    return person.send("POST", f"{team}/league/runs", body, RunView, 201)


def raced(day: str, km: float, seconds: int, climb: int = 0) -> dict[str, object]:
    """Return the run of a race."""
    numbers = {"distance_m": round(km * 1000), "climb_m": climb, "seconds": seconds}
    return {"day": day, **numbers, "track": TRACK}


def boards(
    person: Person, team: str, query: str = "kind=training"
) -> dict[str, list[tuple[int, str, float]]]:
    """Return every board as rank, alias, and value."""
    found = _BOARDS.validate_json(person.call("GET", f"{team}/league/boards?{query}").content)
    return {
        board.key: [(row.rank, row.alias, round(row.value, 1)) for row in board.places]
        for board in found
    }


def runs(person: Person, team: str, query: str = "year=2027") -> list[RunView]:
    """Return the runs of a year."""
    return _RUNS.validate_json(person.call("GET", f"{team}/league/runs?{query}").content)


def enroll(town: Town, team: str, facts: Facts, admin: Person, *athletes: Person) -> UUID:
    """Bring a race into the season, and enroll people in its first distance."""
    path = choose(town, admin, team, facts)
    for athlete in athletes:
        join(athlete, path)
    for row in rows(admin, path).values():
        for status in ("approved", "enrolled"):
            admin.call("PATCH", f"{team}/enrollments/{row.id}", {"status": status})
    return UUID(path.rpartition("/")[2])


def past_race(
    town: Town, team: str, admin: Person, *athletes: Person, facts: Facts | None = None
) -> UUID:
    """Enroll people in a race, and let it happen."""
    race = facts or make_facts(start=town.world.now.date() + timedelta(days=3))
    ident = enroll(town, team, race, admin, *athletes)
    town.pass_time(days=4)
    return ident
