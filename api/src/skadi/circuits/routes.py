"""Routes of the circuits: which races count, and how the team did in them."""

from collections import defaultdict
from datetime import date
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query
from pydantic import BaseModel, Field
from sqlalchemy import delete, select

from skadi.auth.models import User
from skadi.catalog.queries import get_race
from skadi.circuits.models import RaceCircuit
from skadi.circuits.queries import distinct, own_names, races_by_circuit
from skadi.deps import Db
from skadi.fields import Body, Line
from skadi.results.entry import ResultView, result_view
from skadi.results.models import Result
from skadi.season.queries import sections_of
from skadi.teams.access import Lead, Member
from skadi.teams.queries import lock_team

router = APIRouter(prefix="/api/v1/teams/{team_id}", tags=["circuits"])


class CircuitView(BaseModel):
    """A circuit with races of the team."""

    name: str
    # Years with a race, latest first.
    years: list[int]


class CircuitRace(BaseModel):
    """A race that counts for the circuit."""

    race_id: UUID
    name: str
    day: date


class CircuitAthlete(BaseModel):
    """The confirmed results of one athlete in the circuit."""

    user_id: UUID
    alias: str
    results: list[ResultView]


class CircuitSeason(BaseModel):
    """A circuit in one year. Whoever finished more races comes first. There are no points."""

    races: list[CircuitRace]
    athletes: list[CircuitAthlete]


class RaceCircuits(BaseModel):
    """The circuits of a race, by who says so."""

    calendar: list[str]
    team: list[str]


class CircuitNames(Body):
    """Every circuit that the team gives a race, in place of the ones before."""

    names: Annotated[list[Line], Field(max_length=6)]


@router.get("/circuits")
def circuits(access: Member, db: Db) -> list[CircuitView]:
    """List the circuits with a race that the team chose or ran."""
    return [
        CircuitView(name=name, years=sorted({race.start_date.year for race in races}, reverse=True))
        for name, races in races_by_circuit(db, access.team.id).items()
    ]


def _athletes(db: Db, team_id: UUID, race_ids: list[UUID]) -> list[CircuitAthlete]:
    """List who ran some races, with the results in the order of the races."""
    rows = db.execute(
        select(Result, User)
        .join(User, User.id == Result.user_id)
        .where(Result.team_id == team_id, Result.confirmed, Result.race_id.in_(race_ids))
    )
    results: defaultdict[tuple[UUID, str], list[ResultView]] = defaultdict(list)
    for row, user in sorted(rows, key=lambda found: race_ids.index(found[0].race_id)):
        results[user.id, user.alias].append(result_view(row, user))
    found = [
        CircuitAthlete(user_id=user_id, alias=alias, results=own)
        for (user_id, alias), own in results.items()
    ]
    return sorted(found, key=lambda athlete: (-_finished(athlete), athlete.alias))


def _finished(athlete: CircuitAthlete) -> int:
    """Count the finished races."""
    return sum(result.outcome == "finished" for result in athlete.results)


@router.get("/circuits/results")
def circuit_results(
    access: Member,
    db: Db,
    name: Annotated[str, Query(max_length=120)],
    year: Annotated[int, Query(ge=2000, le=2100)],
) -> CircuitSeason:
    """Return the races of a circuit in a year, and how the athletes did."""
    races = [
        race
        for race in races_by_circuit(db, access.team.id).get(name, [])
        if race.start_date.year == year
    ]
    return CircuitSeason(
        races=[
            CircuitRace(race_id=race.id, name=race.facts.name, day=race.start_date)
            for race in races
        ],
        athletes=_athletes(db, access.team.id, [race.id for race in races]),
    )


@router.get("/races/{race_id}/circuits")
def race_circuits(race_id: UUID, access: Member, db: Db) -> RaceCircuits:
    """Return the circuits of a race."""
    race = get_race(db, access.team.id, race_id)
    return RaceCircuits(calendar=race.facts.circuits, team=own_names(db, access.team.id, race_id))


@router.put("/races/{race_id}/circuits")
def set_race_circuits(race_id: UUID, body: CircuitNames, access: Lead, db: Db) -> RaceCircuits:
    """Say which circuits a race counts for. The ones of the calendar stay."""
    team_id = access.team.id
    lock_team(db, team_id)
    race = get_race(db, team_id, race_id)
    access.require_one(sections_of(db, team_id, race_id))
    known = {name.casefold() for name in race.facts.circuits}
    db.execute(
        delete(RaceCircuit).where(RaceCircuit.team_id == team_id, RaceCircuit.race_id == race_id)
    )
    db.add_all(
        RaceCircuit(team_id=team_id, race_id=race_id, name=name)
        for name in distinct(body.names)
        if name.casefold() not in known
    )
    db.commit()
    return race_circuits(race_id, access, db)
