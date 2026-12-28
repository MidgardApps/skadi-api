"""Who to look for in the lists of a race."""

from itertools import groupby

from sqlalchemy import select
from sqlalchemy.orm import Session

from skadi.catalog.models import Race
from skadi.lists.match import Wanted
from skadi.results.models import Result, ResultName
from skadi.season.models import Enrollment, TeamRace

_RUNS = ("approved", "enrolled", "confirmed")


def find_wanted(db: Session, race: Race) -> list[Wanted]:
    """List who runs, gave a name for result lists, and has no result yet."""
    has_result = select(Result.id).where(
        Result.team_id == TeamRace.team_id,
        Result.race_id == TeamRace.race_id,
        Result.user_id == Enrollment.user_id,
    )
    rows = db.execute(
        select(TeamRace.team_id, Enrollment, ResultName.name)
        .join(Enrollment, Enrollment.team_race_id == TeamRace.id)
        .join(ResultName, ResultName.user_id == Enrollment.user_id)
        .where(TeamRace.race_id == race.id, TeamRace.stage != "dropped")
        .where(Enrollment.status.in_(_RUNS), ~has_result.exists())
        .order_by(TeamRace.team_id, Enrollment.user_id, ResultName.name)
    ).all()
    facts = race.facts
    wanted: list[Wanted] = []
    for (team_id, row), names in groupby(rows, key=lambda item: (item[0], item[1])):
        distance = facts.distance(row.distance_id) if row.distance_id else None
        wanted.append(
            Wanted(
                team_id=team_id,
                user_id=row.user_id,
                names=tuple(name for _, _, name in names),
                bib=row.bib or "",
                distance_id=row.distance_id if distance else None,
                kilometres=distance.distance_km if distance else None,
            )
        )
    return wanted
