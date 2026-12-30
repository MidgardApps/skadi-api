"""Tables of results."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import CheckConstraint, ForeignKey, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from skadi.models import Base, Key, TeamRef, UserRef, of_member


class ResultName(Base):
    """A name that an athlete chose to show in result lists, so an admin can match it."""

    __tablename__ = "result_names"

    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    name: Mapped[str] = mapped_column(primary_key=True)


class Result(Base):
    """How one athlete did in one race. Length and climb are kept as they were then."""

    __tablename__ = "results"
    __table_args__ = (
        UniqueConstraint("team_id", "race_id", "user_id"),
        CheckConstraint("outcome in ('finished', 'dnf', 'dns')", name="outcome"),
        CheckConstraint("(outcome = 'finished') = (seconds is not null)", name="seconds"),
    )

    id: Mapped[Key]
    team_id: Mapped[TeamRef]
    user_id: Mapped[UserRef]
    race_id: Mapped[UUID] = mapped_column(ForeignKey("races.id"), index=True)
    distance_name: Mapped[str]
    distance_km: Mapped[float]
    elevation_gain_m: Mapped[int | None]
    outcome: Mapped[str]
    seconds: Mapped[int | None]
    overall_rank: Mapped[int | None]
    gender_rank: Mapped[int | None]
    category_rank: Mapped[int | None]
    category: Mapped[str]
    finishers: Mapped[int | None]
    # A page that the athlete chose to show with the result. The server never opens it.
    link: Mapped[str | None]
    # False while the athlete or an admin has to check a match.
    confirmed: Mapped[bool]
    created_at: Mapped[datetime]


class ResultPage(Base):
    """A page that an athlete gave to read the own result from. Only the worker opens it."""

    __tablename__ = "result_pages"
    __table_args__ = (
        CheckConstraint(
            "state in ('waiting', 'found', 'not_found', 'refused', 'unreadable', 'unreachable')",
            name="state",
        ),
        of_member(),
    )

    team_id: Mapped[UUID] = mapped_column(primary_key=True)
    user_id: Mapped[UUID] = mapped_column(primary_key=True)
    race_id: Mapped[UUID] = mapped_column(
        ForeignKey("races.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    address: Mapped[str]
    # The name to look for, when the athlete wrote one here. It goes once the page was read.
    name: Mapped[str | None]
    distance_name: Mapped[str]
    distance_km: Mapped[float]
    elevation_gain_m: Mapped[int | None]
    state: Mapped[str]
    asked_at: Mapped[datetime]


class ResultRefusal(Base):
    """Somebody deleted the result of an athlete, so no list brings it back. Typing one works."""

    __tablename__ = "result_refusals"
    __table_args__ = (of_member(),)

    team_id: Mapped[UUID] = mapped_column(primary_key=True)
    user_id: Mapped[UUID] = mapped_column(primary_key=True)
    race_id: Mapped[UUID] = mapped_column(
        ForeignKey("races.id", ondelete="CASCADE"), primary_key=True, index=True
    )
