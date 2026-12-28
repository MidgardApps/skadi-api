"""Steps that the tests of circuits share."""

from datetime import date

from pydantic import TypeAdapter

from calendar_kit import make_facts
from people import Json, Person
from skadi.catalog.facts import Facts
from skadi.circuits.routes import CircuitSeason, CircuitView, RaceCircuits

_CIRCUITS = TypeAdapter(list[CircuitView])
CUP = "Troféu das Aldeias"


def in_circuits(name: str, start: date, *circuits: str) -> Facts:
    """Return a race that the calendar puts in some circuits."""
    return make_facts(name, start).model_copy(update={"circuits": list(circuits)})


def circuits_of(person: Person, team: str) -> list[tuple[str, list[int]]]:
    """Return the circuits of a team."""
    reply = person.call("GET", f"{team}/circuits")
    return [(row.name, row.years) for row in _CIRCUITS.validate_json(reply.content)]


def circuit_season(person: Person, team: str, name: str, year: int) -> CircuitSeason:
    """Return a circuit in one year."""
    return person.get(f"{team}/circuits/results?name={name}&year={year}", CircuitSeason)


def give_circuits(person: Person, race: str, *names: str) -> RaceCircuits:
    """Say which circuits a race counts for."""
    path = f"{race.replace('/season/', '/races/')}/circuits"
    return person.send("PUT", path, {"names": list(names)}, RaceCircuits)


def ran(person: Person, race: str, **change: int | str | None) -> None:
    """Enter an own result."""
    body: Json = {"distance_km": 12, "seconds": 5000, "overall_rank": 12, **change}
    person.call("PUT", f"{race.replace('/season/', '/races/')}/results/me", body)
