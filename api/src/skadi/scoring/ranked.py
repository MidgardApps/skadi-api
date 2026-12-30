"""Score races for a team."""

from dataclasses import dataclass
from uuid import UUID

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from skadi.catalog.models import Race
from skadi.deps import Context
from skadi.paging import Position
from skadi.scoring.opinions import Opinions
from skadi.scoring.place import home_km
from skadi.scoring.rules import Scoring
from skadi.scoring.saved import Panel
from skadi.scoring.signals import Subject
from skadi.scoring.totals import Score, score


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


def rank(
    app: Context, db: Session, panel: Panel, scoring: Scoring, races: list[Race]
) -> list[Scored]:
    """Score races with some settings."""
    team, opinions = panel.team, Opinions(db, panel, app.now().date())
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
