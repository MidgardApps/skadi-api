"""Who took part in a race: an enrollment that the team made, or a result of the athlete."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from skadi.results.models import Result
from skadi.season.models import Enrollment, TeamRace


def runners_of(db: Session, team_id: UUID, race_ids: list[UUID]) -> dict[UUID, set[UUID]]:
    """Return who took part in each race. A result that says "did not start" wins."""
    found: dict[UUID, set[UUID]] = {race_id: set() for race_id in race_ids}
    enrolled = db.execute(
        select(TeamRace.race_id, Enrollment.user_id)
        .join(Enrollment, Enrollment.team_race_id == TeamRace.id)
        .where(TeamRace.team_id == team_id, TeamRace.race_id.in_(race_ids))
        .where(Enrollment.status.in_(("enrolled", "confirmed")))
    )
    for race_id, user_id in enrolled:
        found[race_id].add(user_id)
    results = select(Result).where(
        Result.team_id == team_id, Result.race_id.in_(race_ids), Result.confirmed
    )
    for row in db.scalars(results):
        if row.outcome == "dns":
            found[row.race_id].discard(row.user_id)
        else:
            found[row.race_id].add(row.user_id)
    return found


def took_part(db: Session, team_id: UUID, race_id: UUID, user_id: UUID) -> bool:
    """Tell whether somebody took part in a race."""
    return user_id in runners_of(db, team_id, [race_id])[race_id]
