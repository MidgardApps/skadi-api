"""Routes of the league: who takes part, and the boards."""

from calendar import monthrange
from datetime import date
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query
from pydantic import BaseModel

from skadi.deps import App, Db
from skadi.errors import ApiError
from skadi.fields import Body, TextVersion
from skadi.league import consent
from skadi.league.models import LeagueMember
from skadi.league.ranking import Board, Kind, boards
from skadi.teams.access import Member
from skadi.teams.consent import Consent
from skadi.teams.queries import get_section, lock_team

router = APIRouter(prefix="/api/v1/teams/{team_id}/league", tags=["league"])

Year = Annotated[int, Query(ge=2000, le=2100)]
Month = Annotated[int, Query(ge=1, le=12)]


class LeagueView(BaseModel):
    """Whether the caller takes part, and the text to accept before."""

    joined: bool
    consent: Consent


class JoinBody(Body):
    """The text that the member accepted."""

    consent_version: TextVersion


@router.get("")
def league(access: Member, db: Db) -> LeagueView:
    """Tell whether the caller is in the league."""
    own = db.get(LeagueMember, (access.team.id, access.user.id))
    return LeagueView(joined=own is not None, consent=consent.current())


@router.put("/me", status_code=204)
def join_league(body: JoinBody, access: Member, app: App, db: Db) -> None:
    """Take part, after reading the text."""
    if body.consent_version != consent.CURRENT:
        raise ApiError(409, "consent_changed", "O texto mudou. Lê-o outra vez antes de aceitares.")
    lock_team(db, access.team.id)
    row = db.get(LeagueMember, (access.team.id, access.user.id), populate_existing=True)
    row = row or LeagueMember(team_id=access.team.id, user_id=access.user.id)
    row.consent_version, row.joined_at = body.consent_version, app.now()
    db.add(row)
    db.commit()


@router.delete("/me", status_code=204)
def leave_league(access: Member, db: Db) -> None:
    """Leave the league. Every run is deleted now."""
    lock_team(db, access.team.id)
    row = db.get(LeagueMember, (access.team.id, access.user.id), populate_existing=True)
    if row is not None:
        db.delete(row)
    db.commit()


def _period(year: int | None, month: int | None) -> tuple[date, date]:
    """Return the first and the last day of a month, a year, or all time."""
    if year is None:
        if month is not None:
            raise ApiError(422, "year_missing", "Escolhe também o ano.")
        return date.min, date.max
    if month is None:
        return date(year, 1, 1), date(year, 12, 31)
    return date(year, month, 1), date(year, month, monthrange(year, month)[1])


@router.get("/boards")
def league_boards(
    access: Member,
    db: Db,
    kind: Kind,
    year: Year | None = None,
    month: Month | None = None,
    section_id: UUID | None = None,
) -> list[Board]:
    """Return the boards of the trainings or of the races, for a time and a section."""
    period = _period(year, month)
    if section_id is not None:
        get_section(db, access.team.id, section_id)
    return boards(db, access.team.id, access.user.id, kind, period, section_id)
