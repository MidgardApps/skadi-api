"""Which team a request is about, and what the caller may do there."""

from collections.abc import Collection, Mapping
from dataclasses import dataclass, field
from typing import Annotated
from uuid import UUID

from fastapi import Depends
from sqlalchemy import select

from skadi.auth.caller import Caller, CallerInfo
from skadi.auth.models import User
from skadi.auth.sessions import has_rights
from skadi.config import Settings
from skadi.deps import App, Db
from skadi.errors import ApiError, not_found
from skadi.teams.models import Membership, SectionMember, Team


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
    # The sections that this member is in, in any role.
    sections: frozenset[UUID] = field(default=frozenset())
    # An admin of the team or of a section whose session gave no second factor. The fields above
    # then say what an athlete may do, so nothing for admins reaches a route by accident.
    locked: bool = False

    def manages(self, section_id: UUID | None) -> bool:
        """Tell whether the caller decides about a section, or about the whole team."""
        return self.role == "admin" or section_id in self.leads

    def require(self, section_id: UUID | None) -> None:
        """Refuse a caller who does not decide about a section, or about the whole team."""
        if not self.manages(section_id):
            raise self.refusal()

    def manages_one(self, sections: Collection[UUID | None]) -> bool:
        """Tell whether the caller decides about a race that some sections share."""
        return any(self.manages(ident) for ident in sections)

    def require_one(self, sections: Collection[UUID | None]) -> None:
        """Refuse a caller who decides about none of the sections of a race."""
        if not self.manages_one(sections):
            raise self.refusal()

    def belongs(self, section_id: UUID | None) -> bool:
        """Tell whether a race of a section, or of the whole team, is for the caller."""
        return section_id is None or section_id in self.sections

    def require_place(self, section_id: UUID | None) -> None:
        """Refuse a caller who is not in the section of a race."""
        if not self.belongs(section_id):
            title = "Esta prova é de uma secção em que não estás. Entra primeiro na secção."
            raise ApiError(403, "not_in_section", title)

    def refusal(self) -> ApiError:
        """Build the reply for a member who may not do this, or not without a second factor."""
        if self.locked:
            title = "Liga primeiro o segundo fator na tua conta."
            return ApiError(403, "second_factor_needed", title)
        return ApiError(403, "admin_only", "Só os administradores podem fazer isto.")


def make_access(
    settings: Settings, caller: CallerInfo, team: Team, role: str, places: Mapping[UUID, str]
) -> Access:
    """Describe what a member may do in a session. `places` has the role in each section."""
    sections = frozenset(places)
    leads = frozenset(ident for ident, own in places.items() if own == "admin")
    decides = role == "admin" or bool(leads)
    if decides and not has_rights(settings, caller.session):
        return Access(team, caller.user, "athlete", sections=sections, locked=True)
    return Access(team, caller.user, role, team.owner_id == caller.user.id, leads, sections)


def get_member(team_id: UUID, caller: Caller, app: App, db: Db) -> Access:
    """Let members in. For everybody else the team does not exist."""
    own = db.get(Membership, (team_id, caller.user.id))
    team = db.get(Team, team_id) if own else None
    if own is None or team is None:
        raise not_found()
    places = db.scalars(
        select(SectionMember).where(
            SectionMember.team_id == team_id, SectionMember.user_id == caller.user.id
        )
    )
    roles = {row.section_id: row.role for row in places}
    return make_access(app.settings, caller, team, own.role, roles)


Member = Annotated[Access, Depends(get_member)]


def get_admin(access: Member) -> Access:
    """Let admins in."""
    if access.role != "admin":
        raise access.refusal()
    return access


Admin = Annotated[Access, Depends(get_admin)]


def get_lead(access: Member) -> Access:
    """Let the admins of the team and of any section in."""
    if access.role != "admin" and not access.leads:
        raise access.refusal()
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
