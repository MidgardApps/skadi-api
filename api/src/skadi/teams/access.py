"""Which team a request is about, and what the caller may do there."""

from dataclasses import dataclass, field
from typing import Annotated
from uuid import UUID

from fastapi import Depends
from sqlalchemy import select

from skadi.auth.caller import Caller
from skadi.auth.models import User
from skadi.deps import Db
from skadi.errors import ApiError, not_found
from skadi.teams.models import Membership, SectionMember, Team
from skadi.teams.queries import owner_of


@dataclass(frozen=True)
class Access:
    """A member of the team in the path."""

    team: Team
    user: User
    role: str
    # Whether the team belongs to this member.
    owner: bool = False
    # The sections that this member leads.
    leads: frozenset[UUID] = field(default=frozenset())

    def manages(self, section_id: UUID | None) -> bool:
        """Tell whether the caller decides about a section, or about the whole team."""
        return self.role == "admin" or section_id in self.leads

    def require(self, section_id: UUID | None) -> None:
        """Refuse a caller who does not decide about a section, or about the whole team."""
        if not self.manages(section_id):
            raise _admin_only()


def _admin_only() -> ApiError:
    """Build the reply for a member who may not do this."""
    return ApiError(403, "admin_only", "Só os administradores podem fazer isto.")


def get_member(team_id: UUID, caller: Caller, db: Db) -> Access:
    """Let members in. For everybody else the team does not exist."""
    own = db.get(Membership, (team_id, caller.user.id))
    team = db.get(Team, team_id) if own else None
    if own is None or team is None:
        raise not_found()
    leads = db.scalars(
        select(SectionMember.section_id).where(
            SectionMember.team_id == team_id,
            SectionMember.user_id == caller.user.id,
            SectionMember.role == "admin",
        )
    )
    return Access(team, caller.user, own.role, owner_of(db, team) == own.user_id, frozenset(leads))


Member = Annotated[Access, Depends(get_member)]


def get_admin(access: Member) -> Access:
    """Let admins in."""
    if access.role != "admin":
        raise _admin_only()
    return access


Admin = Annotated[Access, Depends(get_admin)]


def get_lead(access: Member) -> Access:
    """Let the admins of the team and of any section in."""
    if access.role != "admin" and not access.leads:
        raise _admin_only()
    return access


Lead = Annotated[Access, Depends(get_lead)]


def get_owner(access: Admin) -> Access:
    """Let the owner in."""
    if not access.owner:
        raise owner_only()
    return access


def owner_only() -> ApiError:
    """Build the reply for an admin who does not own the team."""
    return ApiError(403, "owner_only", "Só o dono da equipa pode fazer isto.")


Owner = Annotated[Access, Depends(get_owner)]
