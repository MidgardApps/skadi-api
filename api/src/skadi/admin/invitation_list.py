"""The invitations of every team for app admins. Nothing else of a team is shown."""

from datetime import datetime
from uuid import UUID

from fastapi import APIRouter
from pydantic import BaseModel
from sqlalchemy import select

from skadi.admin.access import AppAdmin
from skadi.deps import App, Db
from skadi.teams import invitations
from skadi.teams.models import Invitation, Team

router = APIRouter(prefix="/api/v1/admin", tags=["admin"])

_MOST = 200


class AnyInvitation(BaseModel):
    """An invitation into a team that nobody has accepted yet."""

    id: UUID
    email: str
    team: str
    role: str
    expires_at: datetime
    # sending, sent, failed, or expired, as in a team.
    state: str


@router.get("/invitations")
def all_invitations(_caller: AppAdmin, app: App, db: Db) -> list[AnyInvitation]:
    """List the invitations into every team that nobody has accepted, newest first."""
    rows = db.execute(
        select(Invitation, Team.name)
        .join(Team, Team.id == Invitation.team_id)
        .order_by(Invitation.expires_at.desc(), Invitation.email)
        .limit(_MOST)
    ).all()
    states = invitations.states(db, app.now(), [row for row, _ in rows])
    return [
        AnyInvitation(
            id=row.id,
            email=row.email,
            team=name,
            role=row.role,
            expires_at=row.expires_at,
            state=states[row.id],
        )
        for row, name in rows
    ]
