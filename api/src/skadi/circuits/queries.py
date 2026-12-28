"""Find the races of a circuit. The calendar names some circuits, and a team can add its own."""

from collections import defaultdict
from collections.abc import Iterable, Sequence
from itertools import chain
from uuid import UUID

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from skadi.catalog.models import Race
from skadi.circuits.models import RaceCircuit
from skadi.results.models import Result
from skadi.season.models import TeamRace


def distinct(names: Iterable[str]) -> list[str]:
    """Leave out a name that differs from an earlier one only in capital letters."""
    return list({name.casefold(): name for name in reversed(list(names))}.values())[::-1]


def own_names(db: Session, team_id: UUID, race_id: UUID) -> list[str]:
    """List the circuits that the team gave a race."""
    return list(
        db.scalars(
            select(RaceCircuit.name)
            .where(RaceCircuit.team_id == team_id, RaceCircuit.race_id == race_id)
            .order_by(RaceCircuit.name)
        )
    )


def _races_of(db: Session, team_id: UUID) -> Sequence[Race]:
    """List the races that the team chose or ran, oldest first."""
    chosen = select(TeamRace.race_id).where(
        TeamRace.team_id == team_id, TeamRace.stage == "selected"
    )
    ran = select(Result.race_id).where(Result.team_id == team_id)
    return db.scalars(
        select(Race)
        .where(or_(Race.id.in_(chosen), Race.id.in_(ran)))
        .order_by(Race.start_date, Race.id)
    ).all()


def _added(db: Session, team_id: UUID) -> defaultdict[UUID, list[str]]:
    """Return the circuits that the team gave its races, by race."""
    rows = db.scalars(
        select(RaceCircuit).where(RaceCircuit.team_id == team_id).order_by(RaceCircuit.name)
    )
    added: defaultdict[UUID, list[str]] = defaultdict(list)
    for row in rows:
        added[row.race_id].append(row.name)
    return added


def races_by_circuit(db: Session, team_id: UUID) -> dict[str, list[Race]]:
    """Group the races that the team chose or ran, oldest first, by circuit.

    The names that differ only in capital letters are one circuit, with the name of the calendar.
    """
    races, added = _races_of(db, team_id), _added(db, team_id)
    listed = {race.id: race.facts.circuits for race in races}
    of_team = [name for race in races for name in added[race.id]]
    names = distinct([*chain.from_iterable(listed.values()), *of_team])
    by_key = {name.casefold(): name for name in names}
    found: defaultdict[str, list[Race]] = defaultdict(list)
    for race in races:
        for name in distinct([*listed[race.id], *added[race.id]]):
            found[by_key[name.casefold()]].append(race)
    return dict(sorted(found.items()))
