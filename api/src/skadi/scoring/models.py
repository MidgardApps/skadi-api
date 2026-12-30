"""Tables of the settings and the scores of each team and each section.

The attribute `owner_id` is the team or the section, so one code path serves both.
"""

from datetime import date
from uuid import UUID

from sqlalchemy import ForeignKey, Index, desc
from sqlalchemy.orm import Mapped, mapped_column

from skadi.models import Base


class Settings(Base):
    """How somebody ranks races, as JSON. Without a row a preset applies."""

    __abstract__ = True

    owner_id: Mapped[UUID]
    document: Mapped[str]


class State(Base):
    """What the stored scores were made from. Anything else makes them old."""

    __abstract__ = True

    owner_id: Mapped[UUID]
    seen: Mapped[str]


class StoredScore(Base):
    """The score of a race, so that the database sorts, filters, and pages."""

    __abstract__ = True

    owner_id: Mapped[UUID]
    # No foreign key: a merge locks races, and a score must not wait for it while it holds its team.
    # A race that goes away makes the scores old, so the next read drops its row.
    race_id: Mapped[UUID] = mapped_column(primary_key=True)
    start_date: Mapped[date]
    total: Mapped[float]
    home_km: Mapped[float | None]
    stage: Mapped[str | None]
    # The parts of the score, as JSON.
    score: Mapped[str]


def _order(table: str, owner: str) -> tuple[Index]:
    """Index the order of a ranking, which is also its cursor (SQL-KEY-003)."""
    name = f"ix_{table}_ranking"
    return (Index(name, owner, desc("total"), "start_date", "race_id", unique=True),)


class TeamScoring(Settings):
    """The settings of a whole team. A new section starts with them."""

    __tablename__ = "team_scorings"

    owner_id: Mapped[UUID] = mapped_column(
        "team_id", ForeignKey("teams.id", ondelete="CASCADE"), primary_key=True
    )


class RankingState(State):
    """The state of the scores of a whole team."""

    __tablename__ = "ranking_states"

    owner_id: Mapped[UUID] = mapped_column(
        "team_id", ForeignKey("teams.id", ondelete="CASCADE"), primary_key=True
    )


class RaceScore(StoredScore):
    """A score for a whole team."""

    __tablename__ = "race_scores"
    __table_args__ = _order("race_scores", "team_id")

    owner_id: Mapped[UUID] = mapped_column(
        "team_id", ForeignKey("teams.id", ondelete="CASCADE"), primary_key=True
    )


class SectionScoring(Settings):
    """The settings of a section."""

    __tablename__ = "section_scorings"

    owner_id: Mapped[UUID] = mapped_column(
        "section_id", ForeignKey("sections.id", ondelete="CASCADE"), primary_key=True
    )


class SectionRankingState(State):
    """The state of the scores of a section."""

    __tablename__ = "section_ranking_states"

    owner_id: Mapped[UUID] = mapped_column(
        "section_id", ForeignKey("sections.id", ondelete="CASCADE"), primary_key=True
    )


class SectionRaceScore(StoredScore):
    """A score for a section."""

    __tablename__ = "section_race_scores"
    __table_args__ = _order("section_race_scores", "section_id")

    owner_id: Mapped[UUID] = mapped_column(
        "section_id", ForeignKey("sections.id", ondelete="CASCADE"), primary_key=True
    )
