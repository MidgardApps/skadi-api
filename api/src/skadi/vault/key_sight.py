"""What members see of the key of a team or of a section."""

from uuid import UUID

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from skadi.auth.models import User
from skadi.teams.access import Access
from skadi.teams.models import Membership, SectionMember
from skadi.vault.documents import Sealed
from skadi.vault.key_views import AdminKey, Holder, KeyView
from skadi.vault.models import SectionKey, SectionKeyWrap, TeamKey, TeamKeyWrap, UserVault
from skadi.vault.target import key_of

type AnyKey = TeamKey | SectionKey


def copies(db: Session, key: AnyKey | None) -> dict[UUID, str]:
    """Return the sealed copies of one version, by the admin who can open them."""
    if key is None:
        return {}
    rows: list[TeamKeyWrap | SectionKeyWrap] = []
    if isinstance(key, SectionKey):
        own = select(SectionKeyWrap).where(SectionKeyWrap.section_id == key.section_id)
        rows += db.scalars(own.where(SectionKeyWrap.version == key.version))
    else:
        team = select(TeamKeyWrap).where(TeamKeyWrap.team_id == key.team_id)
        rows += db.scalars(team.where(TeamKeyWrap.version == key.version))
    return {row.user_id: row.sealed for row in rows}


def admins_of(
    db: Session, team_id: UUID, section_id: UUID | None, sealed: dict[UUID, str]
) -> list[AdminKey]:
    """List who may have the key: the admins of the team, and those of the section."""
    leads = select(SectionMember.user_id).where(
        SectionMember.section_id == section_id, SectionMember.role == "admin"
    )
    rows = db.execute(
        select(User, UserVault)
        .join(Membership, Membership.user_id == User.id)
        .outerjoin(UserVault, UserVault.user_id == User.id)
        .where(Membership.team_id == team_id)
        .where(or_(Membership.role == "admin", User.id.in_(leads)))
        .order_by(User.alias, User.id)
    )
    return [
        AdminKey(
            user_id=user.id,
            alias=user.alias,
            public_key=vault.public_key if vault else None,
            kem_public_key=vault.kem_public_key if vault else None,
            has_key=user.id in sealed,
        )
        for user, vault in rows
    ]


def _shown(key: AnyKey | None) -> AnyKey | None:
    """Hide the key of a section that went back to the one of the team."""
    gone = isinstance(key, SectionKey) and key.removed_at is not None
    return None if gone else key


def show_key(db: Session, access: Access, section_id: UUID | None = None) -> KeyView:
    """Describe the newest key of a section, or of the team."""
    newest = key_of(db, access.team.id, section_id)
    key, sealed = _shown(newest), copies(db, newest)
    admins = admins_of(db, access.team.id, section_id, sealed)
    own = sealed.get(access.user.id)
    # A removed key keeps its number, so that the next one never gets the number of an old copy.
    return KeyView(
        version=newest.version if newest else 0,
        public_key=key.public_key if key else None,
        kem_public_key=key.kem_public_key if key else None,
        usable=key is not None and key.retired_at is None,
        own_wrap=Sealed.model_validate_json(own) if own else None,
        holders=[Holder(user_id=row.user_id, alias=row.alias) for row in admins],
        admins=admins if access.manages(section_id) else [],
    )
