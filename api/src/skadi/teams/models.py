"""Tables of teams."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import CheckConstraint, ForeignKey, ForeignKeyConstraint, Index, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from skadi.models import Base, Email, Key, TeamRef, of_member

_ROLE = "role in ('admin', 'athlete')"


class Team(Base):
    """A running team and the place it measures distances from."""

    __tablename__ = "teams"
    __table_args__ = (
        CheckConstraint("home_lat between -90 and 90", name="home_lat"),
        CheckConstraint("home_lon between -180 and 180", name="home_lon"),
    )

    id: Mapped[Key]
    name: Mapped[str]
    home_label: Mapped[str]
    home_lat: Mapped[float]
    home_lon: Mapped[float]
    created_at: Mapped[datetime]
    # One of the admins. No cascade: the team goes to another admin before the account goes.
    owner_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), index=True)


class Membership(Base):
    """A person in a team."""

    __tablename__ = "memberships"
    __table_args__ = (CheckConstraint(_ROLE, name="role"),)

    team_id: Mapped[UUID] = mapped_column(
        ForeignKey("teams.id", ondelete="CASCADE"), primary_key=True
    )
    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    role: Mapped[str]
    joined_at: Mapped[datetime]
    # Which text the member accepted to show the address to the admins, and when. Empty hides it.
    address_consent: Mapped[int | None]
    address_shown_at: Mapped[datetime | None]


class Invitation(Base):
    """An open invitation by mail. Accepting or revoking it deletes the row."""

    __tablename__ = "invitations"
    __table_args__ = (
        CheckConstraint(_ROLE, name="role"),
        CheckConstraint("section_role in ('admin', 'athlete')", name="section_role"),
        UniqueConstraint("team_id", "email"),
    )

    id: Mapped[Key]
    team_id: Mapped[TeamRef]
    email: Mapped[Email]
    role: Mapped[str]
    # The section that the person comes into, and what they do there. Without it, no section.
    section_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("sections.id", ondelete="SET NULL"), index=True
    )
    section_role: Mapped[str | None]
    expires_at: Mapped[datetime]


class Section(Base):
    """A part of a team, such as its trail runners, with admins of its own."""

    __tablename__ = "sections"
    __table_args__ = (
        CheckConstraint("kind in ('road', 'trail', 'other')", name="kind"),
        UniqueConstraint("team_id", "name"),
        # Lets the members of a section prove that they are in its team.
        UniqueConstraint("id", "team_id"),
    )

    id: Mapped[Key]
    team_id: Mapped[TeamRef]
    name: Mapped[str]
    kind: Mapped[str]
    created_at: Mapped[datetime]


class SectionMember(Base):
    """A member of a team in one of its sections. Leaving the team ends it."""

    __tablename__ = "section_members"
    __table_args__ = (
        CheckConstraint(_ROLE, name="role"),
        ForeignKeyConstraint(
            ["section_id", "team_id"], ["sections.id", "sections.team_id"], ondelete="CASCADE"
        ),
        of_member(),
        Index(None, "team_id", "user_id"),
    )

    section_id: Mapped[UUID] = mapped_column(primary_key=True)
    user_id: Mapped[UUID] = mapped_column(primary_key=True)
    team_id: Mapped[UUID]
    role: Mapped[str]


class TeamProfile(Base):
    """The name and the photo that a member chose to show to one team. Taking it back deletes it."""

    __tablename__ = "team_profiles"
    __table_args__ = (of_member(),)

    team_id: Mapped[UUID] = mapped_column(primary_key=True)
    user_id: Mapped[UUID] = mapped_column(primary_key=True)
    name: Mapped[str]
    photo: Mapped[bytes | None]
    # Which text the member accepted, and when.
    consent_version: Mapped[int]
    consented_at: Mapped[datetime]
