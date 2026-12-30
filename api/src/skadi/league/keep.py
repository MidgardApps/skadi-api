"""Store and move runs."""

from datetime import date, datetime
from uuid import UUID

from sqlalchemy import extract, func, select
from sqlalchemy.orm import Session

from skadi.errors import ApiError, not_found
from skadi.league.measures import Measures
from skadi.league.models import LeagueMember, Run
from skadi.teams.access import Access
from skadi.teams.queries import lock_team

# More than one run on every day of a year.
_MOST_IN_A_YEAR = 500


def enter_league(db: Session, access: Access) -> None:
    """Lock the team, and refuse somebody who did not join the league."""
    lock_team(db, access.team.id)
    if db.get(LeagueMember, (access.team.id, access.user.id), populate_existing=True) is None:
        raise ApiError(409, "not_in_league", "Entra primeiro na liga da equipa.")


def runs_of(db: Session, team_id: UUID, user_id: UUID, year: int) -> list[Run]:
    """List the runs of one person in one year, latest first."""
    return list(
        db.scalars(
            select(Run)
            .where(Run.team_id == team_id, Run.user_id == user_id)
            .where(Run.day.between(date(year, 1, 1), date(year, 12, 31)))
            .order_by(Run.day.desc(), Run.created_at.desc(), Run.id)
        )
    )


def add_run(db: Session, now: datetime, access: Access, body: Measures, surface: str) -> Run:
    """Add a training. The same file twice counts once, and corrects what an older app measured."""
    old = _older(db, access, body)
    if old is not None:
        return _fill(db, old, body, surface)
    same = select(Run.id).where(
        Run.team_id == access.team.id,
        Run.user_id == access.user.id,
        Run.race_id.is_(None),
        Run.day == body.day,
        Run.distance_m == body.distance_m,
        Run.seconds == body.seconds,
    )
    if db.scalar(same) is not None:
        raise ApiError(409, "run_exists", "Este treino já está na liga.")
    count = select(func.count(Run.id)).where(
        Run.team_id == access.team.id,
        Run.user_id == access.user.id,
        extract("year", Run.day) == body.day.year,
    )
    if (db.scalar(count) or 0) >= _MOST_IN_A_YEAR:
        raise ApiError(409, "too_many", "Já tens o máximo de treinos deste ano.")
    row = Run(team_id=access.team.id, user_id=access.user.id, created_at=now)
    return _fill(db, row, body, surface)


def _older(db: Session, access: Access, body: Measures) -> Run | None:
    """Find the same training from before 1.13.0, which has a wrong time and climb.

    It has no moving time, and its time was at most the real one.
    """
    if body.moving_seconds is None:
        return None
    row: Run | None = db.scalar(
        select(Run)
        .where(
            Run.team_id == access.team.id,
            Run.user_id == access.user.id,
            Run.race_id.is_(None),
            Run.moving_seconds.is_(None),
            Run.day == body.day,
            Run.seconds.between(0.7 * body.seconds, body.seconds + 1),
            Run.distance_m.between(0.98 * body.distance_m, 1.02 * body.distance_m),
        )
        .order_by(func.abs(Run.distance_m - body.distance_m), Run.id)
        .limit(1)
    )
    return row


def put_race_run(
    db: Session, now: datetime, access: Access, race_id: UUID, body: Measures, surface: str
) -> Run:
    """Add or replace the run of a race. A run that an admin hid stays hidden."""
    row = db.scalar(
        select(Run).where(
            Run.team_id == access.team.id, Run.user_id == access.user.id, Run.race_id == race_id
        )
    ) or Run(team_id=access.team.id, user_id=access.user.id, race_id=race_id, created_at=now)
    return _fill(db, row, body, surface)


def _fill(db: Session, row: Run, body: Measures, surface: str) -> Run:
    """Copy what the device measured."""
    for name, value in body.model_dump(exclude={"surface"}).items():
        setattr(row, name, value)
    row.surface = surface
    db.add(row)
    return row


def get_run(db: Session, team_id: UUID, run_id: UUID) -> Run:
    """Return a run of a team."""
    row = db.get(Run, run_id)
    if row is None or row.team_id != team_id:
        raise not_found()
    return row


def move_runs(db: Session, old_race: UUID, new_race: UUID) -> None:
    """Follow a race that the calendar joined with another one."""
    kept = {
        (row.team_id, row.user_id) for row in db.scalars(select(Run).where(Run.race_id == new_race))
    }
    for run in db.scalars(select(Run).where(Run.race_id == old_race)).all():
        if (run.team_id, run.user_id) in kept:
            db.delete(run)
        else:
            run.race_id = new_race
    db.flush()
