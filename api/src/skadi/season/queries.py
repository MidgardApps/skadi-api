"""Find races and enrollments of one team."""

from datetime import date
from uuid import UUID

from sqlalchemy import Row, select
from sqlalchemy.orm import Session

from skadi.auth.models import User
from skadi.catalog.models import Race
from skadi.errors import ApiError, not_found
from skadi.season.models import Enrollment, TeamRace


def entries_of(db: Session, team_id: UUID, race_id: UUID) -> list[TeamRace]:
    """List what a team and its sections decided about a race, the oldest first."""
    return list(
        db.scalars(
            select(TeamRace)
            .where(TeamRace.team_id == team_id, TeamRace.race_id == race_id)
            .order_by(TeamRace.created_at, TeamRace.id)
        )
    )


def sections_of(db: Session, team_id: UUID, race_id: UUID) -> set[UUID | None]:
    """Return whose race it is. The whole team decides about one outside of the season."""
    return {row.section_id for row in entries_of(db, team_id, race_id)} or {None}


def entry_that_runs(db: Session, team_id: UUID, race_id: UUID, user_id: UUID) -> TeamRace | None:
    """Return the entry with which somebody goes to a race. Nobody goes with two."""
    row: TeamRace | None = db.scalar(
        select(TeamRace)
        .join(Enrollment, Enrollment.team_race_id == TeamRace.id)
        .where(TeamRace.team_id == team_id, TeamRace.race_id == race_id)
        .where(Enrollment.user_id == user_id, Enrollment.status != "cancelled")
        .limit(1)
    )
    return row


def enrollment_of(db: Session, team_id: UUID, race_id: UUID, user_id: UUID) -> Enrollment | None:
    """Return the enrollment of somebody for a race: the one that counts, or a cancelled one."""
    row: Enrollment | None = db.scalar(
        select(Enrollment)
        .join(TeamRace, TeamRace.id == Enrollment.team_race_id)
        .where(TeamRace.team_id == team_id, TeamRace.race_id == race_id)
        .where(Enrollment.user_id == user_id)
        # False comes before true, so the one that counts comes before a cancelled one.
        .order_by(Enrollment.status == "cancelled", Enrollment.updated_at.desc())
        .limit(1)
    )
    return row


def check_in_season(db: Session, team_id: UUID, race_id: UUID) -> None:
    """Refuse a race that is not in the season of the team."""
    if not entries_of(db, team_id, race_id):
        raise not_found()


def check_goes_once(db: Session, entry: TeamRace, user_id: UUID) -> None:
    """Refuse a second enrollment for a race, so that nothing counts or costs twice."""
    other = entry_that_runs(db, entry.team_id, entry.race_id, user_id)
    if other is not None and other.id != entry.id:
        title = "Já há uma inscrição nesta prova por outra secção."
        raise ApiError(409, "already_going", title)


def entries(
    db: Session, team_id: UUID, first: date, last: date, section_id: UUID | None = None
) -> list[Row[TeamRace, Race]]:
    """List the races of a season by date, without the dropped ones, also of one section."""
    found = (
        select(TeamRace, Race)
        .join(Race, Race.id == TeamRace.race_id)
        .where(TeamRace.team_id == team_id, TeamRace.stage != "dropped")
        .where(Race.start_date.between(first, last))
        .order_by(Race.start_date, Race.id)
    )
    if section_id is not None:
        found = found.where(TeamRace.section_id == section_id)
    return list(db.execute(found))


def people(db: Session, entry_ids: list[UUID]) -> list[Row[Enrollment, User]]:
    """List who runs, also who cancelled, by alias."""
    rows = db.execute(
        select(Enrollment, User)
        .join(User, User.id == Enrollment.user_id)
        .where(Enrollment.team_race_id.in_(entry_ids))
        .order_by(User.alias, User.id)
    )
    return list(rows)


def own_enrollment(db: Session, entry: TeamRace, user_id: UUID) -> Enrollment | None:
    """Return the enrollment of one person."""
    row: Enrollment | None = db.scalar(
        select(Enrollment).where(Enrollment.team_race_id == entry.id, Enrollment.user_id == user_id)
    )
    return row


def get_enrollment(db: Session, team_id: UUID, enrollment_id: UUID) -> tuple[Enrollment, TeamRace]:
    """Lock and return an enrollment of a team."""
    row = db.get(Enrollment, enrollment_id, with_for_update=True)
    entry = db.get(TeamRace, row.team_race_id) if row else None
    if row is None or entry is None or entry.team_id != team_id:
        raise not_found()
    return row, entry
