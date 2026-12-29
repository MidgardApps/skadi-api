"""Read teams and members."""

from typing import Literal
from uuid import UUID

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from skadi.errors import not_found
from skadi.teams.models import Membership, Section, SectionMember, Team

type Role = Literal["admin", "athlete"]


class TeamSummary(BaseModel):
    """A team of the signed-in account."""

    id: UUID
    name: str
    # What the caller may do now. An admin without a needed second factor is an athlete here.
    role: str


def teams_of(db: Session, user_id: UUID, rights: bool) -> list[TeamSummary]:
    """List the teams of a user. Without `rights` an admin is shown as an athlete."""
    rows = db.execute(
        select(Team, Membership)
        .join(Membership, Membership.team_id == Team.id)
        .where(Membership.user_id == user_id)
        .order_by(Team.name)
    )
    return [
        TeamSummary(id=team.id, name=team.name, role=own.role if rights else "athlete")
        for team, own in rows
    ]


def lock_team(db: Session, team_id: UUID) -> None:
    """Make changes to the members of one team wait for each other."""
    db.execute(select(Team.id).where(Team.id == team_id).with_for_update())


def members_with(db: Session, team_id: UUID, role: Role | None = None) -> list[Membership]:
    """List the memberships of a team, optionally of one role."""
    query = select(Membership).where(Membership.team_id == team_id)
    if role is not None:
        query = query.where(Membership.role == role)
    return list(db.scalars(query))


def oldest_admin(rows: list[Membership]) -> UUID | None:
    """Return the admin who is in the team for the longest time."""
    first = min(rows, key=lambda row: (row.joined_at, row.user_id), default=None)
    return first.user_id if first else None


def get_section(db: Session, team_id: UUID, section_id: UUID) -> Section:
    """Return a section of a team."""
    row = db.get(Section, section_id)
    if row is None or row.team_id != team_id:
        raise not_found()
    return row


def audience(
    db: Session, team_id: UUID, section_id: UUID | None
) -> list[Membership] | list[SectionMember]:
    """List who a race is for: a section, or the whole team."""
    if section_id is None:
        return members_with(db, team_id)
    return list(db.scalars(select(SectionMember).where(SectionMember.section_id == section_id)))
