"""Score races for a team."""

from dataclasses import dataclass
from uuid import UUID

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from skadi.catalog.models import Race
from skadi.deps import Context
from skadi.paging import Position
from skadi.scoring.models import TeamScoring
from skadi.scoring.opinions import Opinions
from skadi.scoring.place import home_km
from skadi.scoring.presets import presets
from skadi.scoring.rules import Scoring
from skadi.scoring.signals import Subject
from skadi.scoring.totals import Score, score
from skadi.teams.models import Team


class Ranked(BaseModel):
    """The score of a race, best first."""

    race_id: UUID
    home_km: float | None
    stage: str | None
    score: Score


@dataclass(frozen=True)
class Scored:
    """A race with its place in the order."""

    position: Position
    ranked: Ranked


def scoring_of(db: Session, team_id: UUID) -> Scoring:
    """Return the settings of a team."""
    row = db.get(TeamScoring, team_id)
    return Scoring.model_validate_json(row.document) if row else presets()[0]


def rank(
    app: Context, db: Session, team: Team, scoring: Scoring, races: list[Race]
) -> list[Scored]:
    """Score races with some settings."""
    opinions = Opinions(db, team.id, app.now().date())
    chosen = opinions.chosen()
    selected = db.scalars(select(Race).where(Race.id.in_(chosen)))
    busy = {race.id: race.start_date for race in selected}
    items = list[Scored]()
    for race in races:
        facts = race.facts
        subject = Subject(
            facts=facts,
            home=(team.home_lat, team.home_lon),
            opinion=opinions.about(race, facts.organizer_slug),
            busy=frozenset(day for race_id, day in busy.items() if race_id != race.id),
        )
        km = home_km(subject)
        found = Ranked(
            race_id=race.id,
            home_km=None if km is None else round(km, 1),
            stage=opinions.stage(race.id),
            score=score(scoring, subject),
        )
        items.append(Scored(Position(found.score.total, race.start_date, race.id), found))
    return items
