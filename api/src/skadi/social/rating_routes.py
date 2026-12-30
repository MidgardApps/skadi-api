"""Routes of ratings."""

from statistics import fmean
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from skadi.auth.models import User
from skadi.catalog.models import Race
from skadi.catalog.queries import get_race
from skadi.deps import App, Db
from skadi.errors import ApiError, not_found
from skadi.fields import Body
from skadi.season.part import took_part
from skadi.social.models import Rating
from skadi.teams.access import Member
from skadi.vault.audit import lock_athlete

router = APIRouter(prefix="/api/v1/teams/{team_id}/races/{race_id}/ratings", tags=["social"])

Mark = Annotated[int, Field(ge=1, le=5)]


class RatingBody(Body):
    """An opinion about one edition."""

    overall: Mark
    # Whether the member would come back: 0 no, 1 maybe, 2 yes. An app older than 1.13.0 sends none.
    again: Annotated[int, Field(ge=0, le=2)] | None = None
    course: Mark | None = None
    aid_stations: Mark | None = None
    organization: Mark | None = None
    value_for_money: Mark | None = None
    tips: Annotated[str, Field(max_length=1000)] = ""


class RatingView(RatingBody):
    """An opinion with its author."""

    user_id: UUID
    alias: str
    year: int


class Ratings(BaseModel):
    """Every edition of the race together."""

    average: float | None
    items: list[RatingView]


@router.get("")
def ratings(race_id: UUID, access: Member, db: Db) -> Ratings:
    """List the opinions of the team about every edition."""
    race = get_race(db, access.team.id, race_id)
    rows = db.execute(
        select(Rating, User)
        .join(User, User.id == Rating.user_id)
        .where(Rating.team_id == access.team.id, Rating.series_key == race.series_key)
        .order_by(Rating.year.desc(), User.alias)
    )
    items = [
        RatingView(
            user_id=user.id,
            alias=user.alias,
            year=row.year,
            overall=row.overall,
            again=row.again,
            course=row.course,
            aid_stations=row.aid_stations,
            organization=row.organization,
            value_for_money=row.value_for_money,
            tips=row.tips,
        )
        for row, user in rows
    ]
    return Ratings(average=fmean(item.overall for item in items) if items else None, items=items)


def _own(db: Session, access: Member, race: Race) -> Rating | None:
    """Return the own opinion about this edition."""
    row: Rating | None = db.scalar(
        select(Rating).where(
            Rating.team_id == access.team.id,
            Rating.user_id == access.user.id,
            Rating.series_key == race.series_key,
            Rating.year == race.start_date.year,
        )
    )
    return row


@router.put("/me", status_code=204)
def rate(race_id: UUID, body: RatingBody, access: Member, app: App, db: Db) -> None:
    """Rate a race that is over, and say whether you would come back. Only for who took part."""
    race = get_race(db, access.team.id, race_id)
    if race.start_date > app.now().date():
        raise ApiError(409, "not_over", "Só podes avaliar depois da prova.")
    # A second click waits for the first and finds its row.
    lock_athlete(db, access.user.id)
    row = _own(db, access, race)
    if row is None:
        if not took_part(db, access.team.id, race.id, access.user.id):
            raise ApiError(409, "not_a_runner", "Só quem fez a prova a pode avaliar.")
        row = Rating(
            team_id=access.team.id,
            user_id=access.user.id,
            series_key=race.series_key,
            year=race.start_date.year,
        )
        db.add(row)
    # An app that does not know the question keeps the answer.
    row.again = row.again if body.again is None else body.again
    row.organizer, row.updated_at = race.facts.organizer_slug, app.now()
    row.overall, row.course, row.aid_stations = body.overall, body.course, body.aid_stations
    row.organization, row.value_for_money = body.organization, body.value_for_money
    row.tips = body.tips
    db.commit()


@router.delete("/me", status_code=204)
def unrate(race_id: UUID, access: Member, db: Db) -> None:
    """Delete the own rating."""
    row = _own(db, access, get_race(db, access.team.id, race_id))
    if row is None:
        raise not_found()
    db.delete(row)
    db.commit()
