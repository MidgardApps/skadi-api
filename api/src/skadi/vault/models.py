"""Tables of keys, envelopes, and the audit log."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import ForeignKey, ForeignKeyConstraint, Text
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column

from skadi.models import Base, Key, TeamRef, UserRef


class UserVault(Base):
    """What the server knows about a vault: a public key, a checksum, and maybe a backup."""

    __tablename__ = "user_vaults"

    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    revision: Mapped[int]
    public_key: Mapped[str]
    # The ML-KEM-768 key of protocol 2. Empty until the vault was opened with a newer client.
    kem_public_key: Mapped[str | None]
    checksum: Mapped[str]
    # Names of the profile fields that have a value, never the values.
    filled_fields: Mapped[list[str]] = mapped_column(ARRAY(Text))
    # The encrypted vault as its own JSON document.
    backup: Mapped[str | None]
    updated_at: Mapped[datetime]


class TeamKey(Base):
    """One version of the public key of a team."""

    __tablename__ = "team_keys"

    team_id: Mapped[UUID] = mapped_column(
        ForeignKey("teams.id", ondelete="CASCADE"), primary_key=True
    )
    version: Mapped[int] = mapped_column(primary_key=True)
    public_key: Mapped[str]
    # With this key, everything for the team is sealed with protocol 2.
    kem_public_key: Mapped[str | None]
    created_at: Mapped[datetime]
    # Set when an admin leaves. Nothing can be shared until there is a new version.
    retired_at: Mapped[datetime | None]


class TeamKeyWrap(Base):
    """The private team key, sealed to one admin."""

    __tablename__ = "team_key_wraps"
    __table_args__ = (
        ForeignKeyConstraint(
            ["team_id", "version"], ["team_keys.team_id", "team_keys.version"], ondelete="CASCADE"
        ),
    )

    team_id: Mapped[UUID] = mapped_column(primary_key=True)
    version: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    sealed: Mapped[str]


class SectionKey(Base):
    """One version of the key of a section, always of protocol 2.

    It opens the enrollment data of the races of the section, and nothing else of the team.
    """

    __tablename__ = "section_keys"
    __table_args__ = (
        ForeignKeyConstraint(
            ["section_id", "team_id"], ["sections.id", "sections.team_id"], ondelete="CASCADE"
        ),
    )

    section_id: Mapped[UUID] = mapped_column(primary_key=True)
    version: Mapped[int] = mapped_column(primary_key=True)
    team_id: Mapped[UUID] = mapped_column(index=True)
    public_key: Mapped[str]
    kem_public_key: Mapped[str]
    created_at: Mapped[datetime]
    # Set when somebody who had the key leaves. Nothing can be shared until there is a new version.
    retired_at: Mapped[datetime | None]
    # Set when the section goes back to the key of the team. The row keeps its number in use.
    removed_at: Mapped[datetime | None]


class SectionKeyWrap(Base):
    """The private key of a section, sealed to one admin of the section or of the team."""

    __tablename__ = "section_key_wraps"
    __table_args__ = (
        ForeignKeyConstraint(
            ["section_id", "version"],
            ["section_keys.section_id", "section_keys.version"],
            ondelete="CASCADE",
        ),
    )

    section_id: Mapped[UUID] = mapped_column(primary_key=True)
    version: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    sealed: Mapped[str]


class DataRequest(Base):
    """A question to an athlete: may the team read these fields for this race?"""

    __tablename__ = "data_requests"

    id: Mapped[Key]
    enrollment_id: Mapped[UUID] = mapped_column(
        ForeignKey("enrollments.id", ondelete="CASCADE"), unique=True
    )
    team_id: Mapped[TeamRef]
    fields: Mapped[list[str]] = mapped_column(ARRAY(Text))
    expires_at: Mapped[datetime] = mapped_column(index=True)


class Envelope(Base):
    """Encrypted fields of one athlete for one race. The row is deleted, never marked."""

    __tablename__ = "envelopes"

    id: Mapped[UUID] = mapped_column(primary_key=True)
    enrollment_id: Mapped[UUID] = mapped_column(
        ForeignKey("enrollments.id", ondelete="CASCADE"), unique=True
    )
    team_id: Mapped[TeamRef]
    user_id: Mapped[UserRef]
    race_id: Mapped[UUID] = mapped_column(ForeignKey("races.id", ondelete="CASCADE"), index=True)
    distance_id: Mapped[UUID]
    # Whose key opens it. Empty for the key of the team.
    section_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("sections.id", ondelete="CASCADE"), index=True
    )
    key_version: Mapped[int]
    fields: Mapped[list[str]] = mapped_column(ARRAY(Text))
    expires_at: Mapped[datetime] = mapped_column(index=True)
    sealed: Mapped[str]
    created_at: Mapped[datetime]
    opened_at: Mapped[datetime | None]


class AuditHandover(Base):
    """A new audit key for the log of an athlete, signed with the key before it."""

    __tablename__ = "audit_handovers"

    athlete_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    position: Mapped[int] = mapped_column(primary_key=True)
    old_public_key: Mapped[str]
    public_key: Mapped[str]
    from_sequence: Mapped[int]
    signature: Mapped[str]


class AuditEntry(Base):
    """One signed line of the log of an athlete."""

    __tablename__ = "audit_entries"

    athlete_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    sequence: Mapped[int] = mapped_column(primary_key=True)
    entry: Mapped[str]
    hash: Mapped[str]
    signature: Mapped[str]
