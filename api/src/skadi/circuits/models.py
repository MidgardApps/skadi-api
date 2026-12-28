"""Table of the circuits that a team knows and the calendar does not."""

from uuid import UUID

from sqlalchemy import ForeignKey
from sqlalchemy.orm import Mapped, mapped_column

from skadi.models import Base


class RaceCircuit(Base):
    """A race that a team counts for a circuit. The ones of the calendar are in its facts."""

    __tablename__ = "race_circuits"

    team_id: Mapped[UUID] = mapped_column(
        ForeignKey("teams.id", ondelete="CASCADE"), primary_key=True
    )
    race_id: Mapped[UUID] = mapped_column(
        ForeignKey("races.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    name: Mapped[str] = mapped_column(primary_key=True)
