"""Tables of the league."""

from datetime import date, datetime
from uuid import UUID

from sqlalchemy import CheckConstraint, ForeignKey, ForeignKeyConstraint, Index, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from skadi.models import Base, Key, of_member


class LeagueMember(Base):
    """A member of a team who chose to take part. Leaving deletes every run."""

    __tablename__ = "league_members"
    __table_args__ = (of_member(),)

    team_id: Mapped[UUID] = mapped_column(primary_key=True)
    user_id: Mapped[UUID] = mapped_column(primary_key=True)
    # Which text the member accepted, and when.
    consent_version: Mapped[int]
    joined_at: Mapped[datetime]


class Run(Base):
    """What a device measured in a file. The file itself stays there."""

    __tablename__ = "runs"
    __table_args__ = (
        ForeignKeyConstraint(
            ["team_id", "user_id"],
            ["league_members.team_id", "league_members.user_id"],
            ondelete="CASCADE",
        ),
        CheckConstraint("surface in ('road', 'trail', 'other')", name="surface"),
        CheckConstraint("(race_id is null) = (track is null)", name="track"),
        CheckConstraint("moving_seconds <= seconds", name="moving_seconds"),
        # One run for each race. A training has no race, so it does not count here.
        UniqueConstraint("team_id", "user_id", "race_id"),
        Index(None, "team_id", "day"),
    )

    id: Mapped[Key]
    team_id: Mapped[UUID]
    user_id: Mapped[UUID]
    race_id: Mapped[UUID | None] = mapped_column(ForeignKey("races.id"), index=True)
    day: Mapped[date]
    surface: Mapped[str]
    distance_m: Mapped[int]
    # What the organizer says about the length of a race.
    course_m: Mapped[int | None]
    climb_m: Mapped[int]
    # The time that the device shows. Before 1.13.0 a training kept its moving time here.
    seconds: Mapped[int]
    # Without the stops. Empty for a run from before 1.13.0.
    moving_seconds: Mapped[int | None]
    descent_m: Mapped[int | None]
    best_1k: Mapped[int | None]
    best_5k: Mapped[int | None]
    best_10k: Mapped[int | None]
    best_half: Mapped[int | None]
    best_marathon: Mapped[int | None]
    # Latitudes and longitudes of a race, simplified on the device.
    track: Mapped[list[tuple[float, float]] | None] = mapped_column(JSONB(none_as_null=True))
    # Why an admin took the run out of the boards.
    hidden_reason: Mapped[str | None]
    created_at: Mapped[datetime]
