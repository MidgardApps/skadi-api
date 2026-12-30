"""The calendar of one person, for calendar apps that cannot sign in."""

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Response
from sqlalchemy import select

from skadi.catalog.models import Race
from skadi.deps import App, Db
from skadi.errors import not_found
from skadi.notices.ics import Appointment, calendar
from skadi.notices.models import CalendarFeed
from skadi.season.models import Enrollment, TeamRace
from skadi.teams.models import Membership, SectionMember
from skadi.tokens import read_link_token

router = APIRouter(prefix="/api/v1/calendar", tags=["notices"])


def _races(app: App, db: Db, user_id: UUID) -> list[Appointment]:
    """List the races that a person goes to, and the open deadlines of the teams."""
    rows = db.execute(
        select(TeamRace, Race, Enrollment)
        .join(Race, Race.id == TeamRace.race_id)
        .join(Membership, Membership.team_id == TeamRace.team_id)
        .outerjoin(
            Enrollment,
            (Enrollment.team_race_id == TeamRace.id)
            & (Enrollment.user_id == user_id)
            & (Enrollment.status != "cancelled"),
        )
        .where(Membership.user_id == user_id, TeamRace.stage == "selected")
        .order_by(Race.start_date)
    ).all()
    inside = select(SectionMember.section_id).where(SectionMember.user_id == user_id)
    sections = {None, *db.scalars(inside)}
    going = {(entry.team_id, race.id) for entry, race, own in rows if own is not None}
    found = []
    for entry, race, own in rows:
        # The deadline of another section, or of a race that is decided, is only noise.
        open_to = entry.section_id in sections and (entry.team_id, race.id) not in going
        if own is not None or open_to:
            found += _appointment(app, entry, race, own is not None)
    return found


def _appointment(app: App, entry: TeamRace, race: Race, goes: bool) -> list[Appointment]:
    """Return the race of somebody who goes, or else the deadline, if there is one."""
    facts = race.facts
    start = race.start_date if goes else entry.deadline
    if start is None:
        return []
    title = facts.name if goes else f"Prazo: {facts.name}"
    link = f"{app.settings.public_url}/equipas/{entry.team_id}/provas/{race.id}"
    uid = f"{entry.id}-{'race' if goes else 'deadline'}"
    return [Appointment(uid, title, facts.municipality, link, start, race.updated_at)]


_ICS: dict[int | str, dict[str, Any]] = {
    200: {"content": {"text/calendar": {"schema": {"type": "string"}}}}
}


@router.get("/{token}.ics", response_class=Response, responses=_ICS)
def feed(token: str, app: App, db: Db) -> Response:
    """Return the calendar. The address is the only key, so it holds no personal data."""
    feed_id = read_link_token(app.settings, "calendar", token)
    row = db.get(CalendarFeed, feed_id) if feed_id else None
    if row is None:
        raise not_found()
    body = calendar("Provas da equipa", _races(app, db, row.user_id))
    return Response(body, media_type="text/calendar; charset=utf-8")
