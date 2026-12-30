"""Routes of the members of a team."""

from datetime import datetime
from uuid import UUID

from fastapi import APIRouter
from pydantic import BaseModel
from sqlalchemy import select

from skadi.auth.models import User
from skadi.deps import App, Db
from skadi.errors import not_found
from skadi.fields import Body
from skadi.teams.access import Access, Admin, Member, owner_only
from skadi.teams.closing import hand_over
from skadi.teams.models import Membership
from skadi.teams.queries import Role, lock_team
from skadi.vault.ending import admin_ended
from skadi.vault.team_keys import member_left

router = APIRouter(prefix="/api/v1", tags=["teams"])


class MemberView(BaseModel):
    """A member, by alias. Admins see the address of a member who agreed to it."""

    user_id: UUID
    alias: str
    role: str
    joined_at: datetime
    email: str | None
    owner: bool


class RoleChange(Body):
    """A new role."""

    role: Role


@router.get("/teams/{team_id}/members")
def members(access: Member, db: Db) -> list[MemberView]:
    """List the members by alias."""
    rows = db.execute(
        select(Membership, User)
        .join(User, User.id == Membership.user_id)
        .where(Membership.team_id == access.team.id)
        .order_by(User.alias)
    )
    return [
        MemberView(
            user_id=user.id,
            alias=user.alias,
            role=row.role,
            joined_at=row.joined_at,
            email=user.email if access.role == "admin" and row.address_shown_at else None,
            owner=user.id == access.team.owner_id,
        )
        for row, user in rows
    ]


def _membership(db: Db, team_id: UUID, user_id: UUID) -> Membership:
    """Lock the team and return one membership."""
    lock_team(db, team_id)
    # Read again under the lock, because the role can change while this request waits for it.
    row = db.get(Membership, (team_id, user_id), populate_existing=True)
    if row is None:
        raise not_found()
    return row


def _end_admin(db: Db, access: Access, user_id: UUID) -> None:
    """Check that the caller may take the rights of an admin away. An owner passes the team on."""
    db.refresh(access.team)
    if access.user.id not in (user_id, access.team.owner_id):
        raise owner_only()
    hand_over(db, access.team.id, user_id)


@router.put("/teams/{team_id}/members/{user_id}", status_code=204)
def change_role(user_id: UUID, body: RoleChange, access: Admin, app: App, db: Db) -> None:
    """Change what a member may do."""
    row = _membership(db, access.team.id, user_id)
    if row.role == "admin" and body.role != "admin":
        _end_admin(db, access, user_id)
        admin_ended(app, db, access.team.id, user_id)
    row.role = body.role
    db.commit()


@router.delete("/teams/{team_id}/members/{user_id}", status_code=204)
def remove_member(user_id: UUID, access: Member, app: App, db: Db) -> None:
    """Remove a member. Athletes can only remove themselves."""
    if access.role != "admin" and user_id != access.user.id:
        raise access.refusal() if access.locked else not_found()
    row = _membership(db, access.team.id, user_id)
    if row.role == "admin":
        _end_admin(db, access, user_id)
    member_left(app, db, access.team.id, user_id, row.role)
    db.delete(row)
    db.commit()
