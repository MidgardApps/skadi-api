"""Routes of the sections of a team, such as road and trail, and of their members."""

from collections import Counter
from typing import Literal
from uuid import UUID

from fastapi import APIRouter
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from skadi.auth.models import User
from skadi.deps import App, Context, Db
from skadi.errors import ApiError, not_found
from skadi.fields import Body, Line
from skadi.scoring.saved import copy_scoring
from skadi.season.settled import leave_section
from skadi.teams.access import Access, Admin, Member
from skadi.teams.models import Membership, Section, SectionMember
from skadi.teams.queries import Role, get_section, lock_team
from skadi.vault.ending import retire_sections

router = APIRouter(prefix="/api/v1/teams/{team_id}/sections", tags=["teams"])

_MOST = 20

type Kind = Literal["road", "trail", "other"]


class SectionBody(Body):
    """Name and kind of a section."""

    name: Line
    kind: Kind = "other"


class SectionView(BaseModel):
    """A section as a member of the team sees it."""

    id: UUID
    name: str
    # `road`, `trail`, or `other`. The list can grow.
    kind: str
    members: int
    # `admin`, `athlete`, or empty for somebody who is not in it.
    role: str | None


class SectionMemberView(BaseModel):
    """Somebody in a section, by alias."""

    user_id: UUID
    alias: str
    role: str


class SectionRole(Body):
    """What a member does in a section."""

    role: Role = "athlete"


def _views(db: Db, access: Access, rows: list[Section]) -> list[SectionView]:
    """Describe sections with their size and the place of the caller in them."""
    people = db.scalars(select(SectionMember).where(SectionMember.team_id == access.team.id)).all()
    size = Counter(row.section_id for row in people)
    own = {row.section_id: row.role for row in people if row.user_id == access.user.id}
    return [
        SectionView(
            id=row.id, name=row.name, kind=row.kind, members=size[row.id], role=own.get(row.id)
        )
        for row in rows
    ]


@router.get("")
def sections(access: Member, db: Db) -> list[SectionView]:
    """List the sections by name."""
    found = select(Section).where(Section.team_id == access.team.id).order_by(Section.name)
    return _views(db, access, list(db.scalars(found)))


def _keep(db: Db) -> None:
    """Store a section. Two sections of a team cannot have one name."""
    try:
        db.commit()
    except IntegrityError as error:
        db.rollback()
        raise _name_taken() from error


def _name_taken() -> ApiError:
    """Build the reply for a name that another section has."""
    return ApiError(409, "name_taken", "Já existe uma secção com este nome.")


@router.post("", status_code=201)
def add_section(body: SectionBody, access: Admin, app: App, db: Db) -> SectionView:
    """Add a section. It starts with the criteria of the team."""
    lock_team(db, access.team.id)
    if len(_views(db, access, _all(db, access))) >= _MOST:
        raise ApiError(409, "too_many", "A equipa já tem o máximo de secções.")
    row = Section(team_id=access.team.id, name=body.name, kind=body.kind, created_at=app.now())
    db.add(row)
    try:
        db.flush()
        copy_scoring(db, row)
    except IntegrityError as error:
        db.rollback()
        raise _name_taken() from error
    db.commit()
    return _views(db, access, [row])[0]


def _all(db: Db, access: Access) -> list[Section]:
    """Return every section of the team."""
    return list(db.scalars(select(Section).where(Section.team_id == access.team.id)))


@router.put("/{section_id}")
def change_section(section_id: UUID, body: SectionBody, access: Admin, db: Db) -> SectionView:
    """Change the name or the kind of a section."""
    row = get_section(db, access.team.id, section_id)
    row.name, row.kind = body.name, body.kind
    _keep(db)
    return _views(db, access, [row])[0]


@router.delete("/{section_id}", status_code=204)
def delete_section(section_id: UUID, access: Admin, app: App, db: Db) -> None:
    """Delete a section. Its races stay, and belong to the whole team."""
    lock_team(db, access.team.id)
    section = get_section(db, access.team.id, section_id)
    leave_section(app, db, access.team.id, section_id)
    db.delete(section)
    db.commit()


@router.get("/{section_id}/members")
def section_members(section_id: UUID, access: Member, db: Db) -> list[SectionMemberView]:
    """List who is in a section, by alias."""
    row = get_section(db, access.team.id, section_id)
    found = db.execute(
        select(SectionMember, User)
        .join(User, User.id == SectionMember.user_id)
        .where(SectionMember.section_id == row.id)
        .order_by(User.alias, User.id)
    )
    return [
        SectionMemberView(user_id=user.id, alias=user.alias, role=own.role) for own, user in found
    ]


def _check_change(
    access: Access, row: SectionMember, before: str | None, after: str | None
) -> None:
    """Refuse a change by somebody who may not make it.

    The admins of a section choose its admins and athletes. Only the admins of the team take the
    rights of another admin away. Everybody comes and goes as they like.
    """
    if access.role == "admin":
        return
    own = row.user_id == access.user.id
    if before == "admin" and after != "admin" and not own:
        raise ApiError(403, "admin_only", "Só os administradores da equipa podem fazer isto.")
    if after == "admin" or not own:
        access.require(row.section_id)


def _end_lead(
    app: Context,
    db: Db,
    member: Membership,
    section_id: UUID,
    before: str | None,
    after: str | None,
) -> None:
    """End the key of a section when one of its admins stops. An admin of the team keeps it."""
    if before == "admin" and after != "admin" and member.role != "admin":
        retire_sections(app, db, member.team_id, {section_id})


@router.put("/{section_id}/members/{user_id}", status_code=204)
def put_member(
    section_id: UUID, user_id: UUID, body: SectionRole, access: Member, app: App, db: Db
) -> None:
    """Bring a member of the team into a section, or change what they do there."""
    lock_team(db, access.team.id)
    section = get_section(db, access.team.id, section_id)
    row = db.get(SectionMember, (section_id, user_id), populate_existing=True)
    before = row.role if row else None
    row = row or SectionMember(section_id=section.id, user_id=user_id, team_id=access.team.id)
    _check_change(access, row, before, body.role)
    member = db.get(Membership, (access.team.id, user_id), populate_existing=True)
    if member is None:
        raise not_found()
    row.role = body.role
    db.add(row)
    _end_lead(app, db, member, section_id, before, body.role)
    db.commit()


@router.delete("/{section_id}/members/{user_id}", status_code=204)
def remove_section_member(
    section_id: UUID, user_id: UUID, access: Member, app: App, db: Db
) -> None:
    """Take somebody out of a section. They stay in the team."""
    lock_team(db, access.team.id)
    get_section(db, access.team.id, section_id)
    row = db.get(SectionMember, (section_id, user_id), populate_existing=True)
    if row is None:
        raise not_found()
    _check_change(access, row, row.role, None)
    member = db.get_one(Membership, (access.team.id, user_id), populate_existing=True)
    _end_lead(app, db, member, section_id, row.role, None)
    db.delete(row)
    db.commit()
