"""Who to look for in the lists of a race."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from skadi.catalog.models import Race
from skadi.lists.match import Wanted
from skadi.results.models import Result, ResultName, ResultRefusal
from skadi.season.models import Enrollment, TeamRace

_RUNS = ("approved", "enrolled", "confirmed")


def find_wanted(db: Session, race: Race) -> list[Wanted]:
    """List who runs, gave a name for result lists, and neither has a result nor deleted one."""
    has_result = select(Result.id).where(
        Result.team_id == TeamRace.team_id,
        Result.race_id == TeamRace.race_id,
        Result.user_id == Enrollment.user_id,
    )
    refused = select(ResultRefusal.user_id).where(
        ResultRefusal.team_id == TeamRace.team_id,
        ResultRefusal.race_id == TeamRace.race_id,
        ResultRefusal.user_id == Enrollment.user_id,
    )
    rows = db.execute(
        select(TeamRace.team_id, Enrollment, ResultName.name)
        .join(Enrollment, Enrollment.team_race_id == TeamRace.id)
        .join(ResultName, ResultName.user_id == Enrollment.user_id)
        .where(TeamRace.race_id == race.id, TeamRace.stage != "dropped")
        .where(Enrollment.status.in_(_RUNS), ~has_result.exists(), ~refused.exists())
        .order_by(TeamRace.team_id, Enrollment.user_id, ResultName.name)
    ).all()
    runners: dict[UUID, tuple[UUID, Enrollment, list[str]]] = {}
    for team_id, row, name in rows:
        runners.setdefault(row.id, (team_id, row, []))[2].append(name)
    facts = race.facts
    wanted: list[Wanted] = []
    for team_id, row, names in runners.values():
        distance = facts.distance(row.distance_id) if row.distance_id else None
        wanted.append(
            Wanted(
                team_id=team_id,
                user_id=row.user_id,
                names=tuple(names),
                bib=row.bib or "",
                distance_id=row.distance_id if distance else None,
                kilometres=distance.distance_km if distance else None,
            )
        )
    return wanted
