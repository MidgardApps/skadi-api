"""Find races. Every query is limited to what one team may see."""

from datetime import date
from uuid import UUID

from sqlalchemy import ColumnElement, Select, or_, select, tuple_
from sqlalchemy.orm import Session

from skadi.catalog.models import Race
from skadi.errors import not_found
from skadi.paging import Position


def visible(team_id: UUID) -> ColumnElement[bool]:
    """Match the races of the calendar and the own races of a team."""
    return or_(Race.source_id.is_not(None), Race.team_id == team_id)


def _between(team_id: UUID, first: date, last: date | None) -> Select[Race]:
    """Select the races of a period by date."""
    query = select(Race).where(visible(team_id), Race.start_date >= first)
    if last is not None:
        query = query.where(Race.start_date <= last)
    return query.where(Race.withdrawn.is_(False)).order_by(Race.start_date, Race.id)


def races_between(
    db: Session, team_id: UUID, first: date, last: date | None, most: int | None = None
) -> list[Race]:
    """List the races of a period by date, at most some of them."""
    return list(db.scalars(_between(team_id, first, last).limit(most)))


def race_page(
    db: Session, team_id: UUID, period: tuple[date, date | None], limit: int, after: Position | None
) -> list[Race]:
    """List some races of a period by date, from the one after a position."""
    query = _between(team_id, *period).limit(limit)
    if after is not None:
        query = query.where(tuple_(Race.start_date, Race.id) > (after.day, after.race_id))
    return list(db.scalars(query))


def get_race(db: Session, team_id: UUID, race_id: UUID) -> Race:
    """Return a race that the team may see."""
    race: Race | None = db.scalar(select(Race).where(visible(team_id), Race.id == race_id))
    if race is None:
        raise not_found()
    return race


def own_race(db: Session, team_id: UUID, race_id: UUID) -> Race:
    """Return a race that the team added itself."""
    race = get_race(db, team_id, race_id)
    if race.team_id != team_id:
        raise not_found()
    return race
