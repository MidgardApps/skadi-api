"""Tables of the settings and the scores of each team."""

from datetime import date
from uuid import UUID

from sqlalchemy import ForeignKey, Index, desc
from sqlalchemy.orm import Mapped, mapped_column

from skadi.models import Base


class TeamScoring(Base):
    """How a team ranks races, as JSON. Without a row the first preset applies."""

    __tablename__ = "team_scorings"

    team_id: Mapped[UUID] = mapped_column(
        ForeignKey("teams.id", ondelete="CASCADE"), primary_key=True
    )
    document: Mapped[str]


class RankingState(Base):
    """What the stored scores of a team were made from. Anything else makes them old."""

    __tablename__ = "ranking_states"

    team_id: Mapped[UUID] = mapped_column(
        ForeignKey("teams.id", ondelete="CASCADE"), primary_key=True
    )
    seen: Mapped[str]


class RaceScore(Base):
    """The score of a race for a team, so that the database sorts, filters, and pages."""

    __tablename__ = "race_scores"
    __table_args__ = (
        # The order of the ranking, which is also its cursor (SQL-KEY-003).
        Index(
            "ix_race_scores_ranking", "team_id", desc("total"), "start_date", "race_id", unique=True
        ),
    )

    team_id: Mapped[UUID] = mapped_column(
        ForeignKey("teams.id", ondelete="CASCADE"), primary_key=True
    )
    # No foreign key: a merge locks races, and a score must not wait for it while it holds its team.
    # A race that goes away makes the scores old, so the next read drops its row.
    race_id: Mapped[UUID] = mapped_column(primary_key=True)
    start_date: Mapped[date]
    total: Mapped[float]
    home_km: Mapped[float | None]
    stage: Mapped[str | None]
    # The parts of the score, as JSON.
    score: Mapped[str]
