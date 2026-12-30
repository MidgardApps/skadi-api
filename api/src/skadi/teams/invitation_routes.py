"""Routes of invitations."""

from datetime import datetime
from uuid import UUID

from fastapi import APIRouter
from pydantic import BaseModel
from sqlalchemy import select

from skadi.auth.caller import Caller
from skadi.auth.throttle import INVITE_ADDRESS, INVITE_SENDER, spend
from skadi.deps import App, Db
from skadi.errors import not_found
from skadi.fields import Address, Body, Line, Password, Secret
from skadi.teams import invitations
from skadi.teams.access import Access, Lead
from skadi.teams.models import Invitation, Section, Team
from skadi.teams.queries import Role, TeamSummary, get_section, lock_team

router = APIRouter(prefix="/api/v1", tags=["teams"])


class InvitationBody(Body):
    """Who to invite."""

    email: Address
    role: Role = "athlete"
    # Brings the person into a section at once. An admin of a section has to name it.
    section_id: UUID | None = None
    section_role: Role = "athlete"


class InvitationView(BaseModel):
    """An invitation that nobody has accepted yet."""

    id: UUID
    email: str
    role: str
    # Empty for an invitation that names no section.
    section_id: UUID | None
    section_role: str | None
    expires_at: datetime
    # sending, sent, failed, or expired. `sent` means that the mail server took the mail.
    state: str


class InvitationToken(Body):
    """The token of an invitation link."""

    token: Secret


class InvitedAccount(Body):
    """An account for an invited address that has none. The alias is optional."""

    token: Secret
    alias: Line | None = None
    password: Password


class InvitationPreview(BaseModel):
    """What an invited person sees before accepting."""

    team: str
    email: str
    role: str
    # The name of the section, and what the person does there. Empty without one.
    section: str | None
    section_role: str | None


@router.post("/teams/{team_id}/invitations", status_code=201)
def create_invitation(body: InvitationBody, access: Lead, app: App, db: Db) -> InvitationView:
    """Invite somebody by mail, into the team or into one of its sections."""
    place = _place(db, access, body)
    team_id = access.team.id
    spend(app, db, INVITE_SENDER, str(access.user.id))
    spend(app, db, INVITE_ADDRESS, body.email)
    # A second click waits for the first and replaces its row.
    lock_team(db, team_id)
    row = invitations.invite(app, db, access, body.email, place)
    db.commit()
    return _invitation(row, "sending")


def _place(db: Db, access: Access, body: InvitationBody) -> invitations.Place:
    """Read what the person will do. An admin of a section invites only athletes, and into it."""
    if body.role == "admin":
        access.require(None)
    access.require(body.section_id)
    section = get_section(db, access.team.id, body.section_id) if body.section_id else None
    return invitations.Place(body.role, section, body.section_role)


def _invitation(row: Invitation, state: str) -> InvitationView:
    """Describe an invitation to an admin."""
    return InvitationView(
        id=row.id,
        email=row.email,
        role=row.role,
        section_id=row.section_id,
        section_role=row.section_role if row.section_id else None,
        expires_at=row.expires_at,
        state=state,
    )


@router.get("/teams/{team_id}/invitations")
def list_invitations(access: Lead, app: App, db: Db) -> list[InvitationView]:
    """List the invitations that nobody has accepted, also the expired ones of the last 30 days.

    An admin of a section sees those into it.
    """
    found = db.scalars(
        select(Invitation).where(Invitation.team_id == access.team.id).order_by(Invitation.email)
    ).all()
    rows = [row for row in found if invitations.may_manage(access, row)]
    states = invitations.states(db, app.now(), rows)
    return [_invitation(row, states[row.id]) for row in rows]


@router.delete("/teams/{team_id}/invitations/{invitation_id}", status_code=204)
def revoke_invitation(invitation_id: UUID, access: Lead, db: Db) -> None:
    """Revoke an invitation. Its link stops working."""
    row = db.get(Invitation, invitation_id)
    if row is None or row.team_id != access.team.id:
        raise not_found()
    if not invitations.may_manage(access, row):
        raise access.refusal()
    db.delete(row)
    db.commit()


@router.post("/invitations/preview")
def preview_invitation(body: InvitationToken, app: App, db: Db) -> InvitationPreview:
    """Describe an invitation to the person who has its link."""
    row = invitations.open_invitation(app, db, body.token)
    team = db.get_one(Team, row.team_id)
    section = db.get(Section, row.section_id) if row.section_id else None
    return InvitationPreview(
        team=team.name,
        email=row.email,
        role=row.role,
        section=section.name if section else None,
        section_role=row.section_role if section else None,
    )


@router.post("/invitations/accept")
def accept_invitation(body: InvitationToken, caller: Caller, app: App, db: Db) -> TeamSummary:
    """Join a team with the signed-in account."""
    row = invitations.open_invitation(app, db, body.token)
    team = db.get_one(Team, row.team_id)
    result = TeamSummary(id=team.id, name=team.name, role=row.role)
    invitations.join(app, db, row, caller.user)
    db.commit()
    return result


@router.post("/invitations/register", status_code=204)
def register_invited(body: InvitedAccount, app: App, db: Db) -> None:
    """Create an account from an invitation. The person signs in afterwards."""
    row = invitations.open_invitation(app, db, body.token)
    invitations.join_as_new(app, db, row, body.alias, body.password)
    db.commit()
