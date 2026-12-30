"""Whose key opens the data of an enrollment: the one of a section, or the one of the team."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from skadi.season.models import TeamRace
from skadi.vault.models import SectionKey, TeamKey


def newest_key(db: Session, team_id: UUID) -> TeamKey | None:
    """Return the latest version of the key of a team, also when it is retired."""
    row: TeamKey | None = db.scalar(
        select(TeamKey).where(TeamKey.team_id == team_id).order_by(TeamKey.version.desc()).limit(1)
    )
    return row


def newest_section_key(db: Session, section_id: UUID) -> SectionKey | None:
    """Return the latest version of the key of a section, also when it is retired or removed."""
    row: SectionKey | None = db.scalar(
        select(SectionKey)
        .where(SectionKey.section_id == section_id)
        .order_by(SectionKey.version.desc())
        .limit(1)
    )
    return row


def key_of(db: Session, team_id: UUID, section_id: UUID | None) -> TeamKey | SectionKey | None:
    """Return the latest version of the key of a section, or of the team without one."""
    if section_id is None:
        return newest_key(db, team_id)
    return newest_section_key(db, section_id)


def key_sections(db: Session, team_id: UUID) -> set[UUID]:
    """Return the sections of a team that have a key of their own, also a retired one."""
    rows = select(SectionKey.section_id).where(
        SectionKey.team_id == team_id, SectionKey.removed_at.is_(None)
    )
    return set(db.scalars(rows))


def key_section(db: Session, entry: TeamRace) -> UUID | None:
    """Return the section whose key opens the data for a race. Empty means the key of the team."""
    return entry.section_id if entry.section_id in key_sections(db, entry.team_id) else None
