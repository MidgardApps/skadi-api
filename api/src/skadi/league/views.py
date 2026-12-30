"""What a client reads about the league."""

from collections.abc import Iterable
from datetime import date
from uuid import UUID

from pydantic import BaseModel
from sqlalchemy import select

from skadi.auth.models import User
from skadi.catalog.models import Race
from skadi.deps import Db
from skadi.league.models import Run


class RunView(BaseModel):
    """A run for the athlete and for the admins."""

    id: UUID
    user_id: UUID
    # Empty for a training.
    race_id: UUID | None
    race_name: str | None
    day: date
    # `road`, `trail`, or `other`. The list can grow.
    surface: str
    distance_m: int
    climb_m: int
    seconds: int
    # Empty for a run from an older app. Its `seconds` can be the moving time.
    moving_seconds: int | None
    descent_m: int | None
    # Why an admin took it out of the boards.
    hidden_reason: str | None


class RaceRunView(BaseModel):
    """The run of a member in a race, with its course, for the team."""

    user_id: UUID
    alias: str
    distance_m: int
    climb_m: int
    seconds: int
    track: list[tuple[float, float]]


def run_views(db: Db, rows: Iterable[Run]) -> list[RunView]:
    """Describe runs with the names of their races."""
    listed = list(rows)
    races = select(Race).where(Race.id.in_([row.race_id for row in listed if row.race_id]))
    names = {race.id: race.facts.name for race in db.scalars(races)}
    return [
        RunView(
            id=row.id,
            user_id=row.user_id,
            race_id=row.race_id,
            race_name=names.get(row.race_id) if row.race_id else None,
            day=row.day,
            surface=row.surface,
            distance_m=row.distance_m,
            climb_m=row.climb_m,
            seconds=row.seconds,
            moving_seconds=row.moving_seconds,
            descent_m=row.descent_m,
            hidden_reason=row.hidden_reason,
        )
        for row in listed
    ]


def race_views(db: Db, team_id: UUID, race_id: UUID) -> list[RaceRunView]:
    """Describe the runs of a race, longest first."""
    rows = db.execute(
        select(Run, User)
        .join(User, User.id == Run.user_id)
        .where(Run.team_id == team_id, Run.race_id == race_id, Run.hidden_reason.is_(None))
        .order_by(Run.distance_m.desc(), Run.seconds, Run.id)
    )
    return [
        RaceRunView(
            user_id=user.id,
            alias=user.alias,
            distance_m=run.distance_m,
            climb_m=run.climb_m,
            seconds=run.seconds,
            track=run.track or [],
        )
        for run, user in rows
    ]
