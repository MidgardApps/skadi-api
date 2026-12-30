"""Routes of the key of a section. It opens the enrollment data of the races of that section."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import Field
from sqlalchemy import select, update

from skadi.deps import App, Db
from skadi.fields import Body
from skadi.season.models import TeamRace
from skadi.teams.access import Access, Admin, Lead, Member
from skadi.teams.queries import get_section, lock_team
from skadi.vault.documents import KemPublicKey, PublicKey
from skadi.vault.ending import align, follow, lock_sharers, retire_sections
from skadi.vault.key_copies import check_new, pass_on, start
from skadi.vault.key_sight import show_key
from skadi.vault.key_views import KeyView, WrapBody, Wraps
from skadi.vault.models import SectionKey
from skadi.vault.sharing import ask_again

router = APIRouter(prefix="/api/v1/teams/{team_id}/sections/{section_id}/key", tags=["vault"])


class SectionKeyBody(Body):
    """A new version of the key of a section. It is always one of protocol 2."""

    version: Annotated[int, Field(ge=1)]
    public_key: PublicKey
    kem_public_key: KemPublicKey
    wraps: Wraps


def get_keeper(section_id: UUID, access: Lead) -> Access:
    """Let the admins of the team and of this section in."""
    access.require(section_id)
    return access


Keeper = Annotated[Access, Depends(get_keeper)]


def _entries(db: Db, section_id: UUID) -> list[TeamRace]:
    """List the races of a section."""
    return list(db.scalars(select(TeamRace).where(TeamRace.section_id == section_id)))


@router.get("")
def get_section_key(section_id: UUID, access: Member, db: Db) -> KeyView:
    """Return the key of a section. Without one, the key of the team opens its data."""
    get_section(db, access.team.id, section_id)
    return show_key(db, access, section_id)


@router.post("", status_code=201)
def create_section_key(
    section_id: UUID, body: SectionKeyBody, access: Keeper, app: App, db: Db
) -> KeyView:
    """Start a new version. What is sealed to the old one, or to the team, is asked for again."""
    lock_team(db, access.team.id)
    get_section(db, access.team.id, section_id)
    check_new(db, access, body.version, body.wraps, section_id)
    retire_sections(app, db, access.team.id, {section_id})
    key = SectionKey(
        section_id=section_id,
        version=body.version,
        team_id=access.team.id,
        public_key=body.public_key,
        kem_public_key=body.kem_public_key,
        created_at=app.now(),
    )
    start(db, key, body.wraps)
    align(app, db, _entries(db, section_id))
    ask_again(app, db, access.team.id, body.version, section_id)
    db.commit()
    return show_key(db, access, section_id)


@router.post("/{version}/wraps", status_code=204)
def give_section_key(
    section_id: UUID, version: int, body: WrapBody, access: Keeper, db: Db
) -> None:
    """Let another admin of the section or of the team open its envelopes."""
    lock_team(db, access.team.id)
    get_section(db, access.team.id, section_id)
    pass_on(db, access, version, body, section_id)
    db.commit()


@router.delete("", status_code=204)
def remove_section_key(section_id: UUID, access: Admin, app: App, db: Db) -> None:
    """Go back to the key of the team. Athletes are asked again."""
    lock_team(db, access.team.id)
    get_section(db, access.team.id, section_id)
    lock_sharers(db, access.team.id)
    db.execute(
        update(SectionKey)
        .where(SectionKey.section_id == section_id, SectionKey.removed_at.is_(None))
        .values(removed_at=app.now())
    )
    for entry in _entries(db, section_id):
        follow(app, db, entry)
    retire_sections(app, db, access.team.id, {section_id})
    db.commit()
