"""Who ranks races, and with which settings."""

from dataclasses import dataclass
from uuid import UUID

from sqlalchemy.orm import Session

from skadi.scoring.models import (
    RaceScore,
    RankingState,
    SectionRaceScore,
    SectionRankingState,
    SectionScoring,
    Settings,
    State,
    StoredScore,
    TeamScoring,
)
from skadi.scoring.presets import presets
from skadi.scoring.rules import Scoring
from skadi.teams.models import Section, Team

# The preset that a section starts with when its team has no settings. Other kinds start with trail.
_BY_KIND = {"road": "road"}


@dataclass(frozen=True)
class Panel:
    """A team, or one of its sections, that ranks races."""

    team: Team
    section: Section | None = None

    @property
    def id(self) -> UUID:
        """Return the id of the section, or else of the team."""
        return self.section.id if self.section else self.team.id

    @property
    def settings(self) -> type[Settings]:
        """Return the table of the settings."""
        return SectionScoring if self.section else TeamScoring

    @property
    def state(self) -> type[State]:
        """Return the table that says what the scores were made from."""
        return SectionRankingState if self.section else RankingState

    @property
    def scores(self) -> type[StoredScore]:
        """Return the table of the scores."""
        return SectionRaceScore if self.section else RaceScore

    def considers(self, section_id: UUID | None) -> bool:
        """Tell whether a decision about a race counts here. A section skips those of others."""
        return self.section is None or section_id in (None, self.section.id)


def scoring_of(db: Session, panel: Panel) -> Scoring:
    """Return the settings of a team or a section."""
    row = db.get(panel.settings, panel.id)
    if row is not None:
        return Scoring.model_validate_json(row.document)
    if panel.section is None:
        return presets()[0]
    wanted = _BY_KIND.get(panel.section.kind, "trail")
    return next(item for item in presets() if item.preset == wanted)


def keep_scoring(db: Session, panel: Panel, scoring: Scoring) -> None:
    """Store the settings of a team or a section."""
    db.merge(panel.settings(owner_id=panel.id, document=scoring.model_dump_json()))


def copy_scoring(db: Session, section: Section) -> None:
    """Give a new section the settings that its team chose."""
    row = db.get(TeamScoring, section.team_id)
    if row is not None:
        db.add(SectionScoring(owner_id=section.id, document=row.document))
