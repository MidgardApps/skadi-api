"""The races of a year as those who ran them see them, to choose the next season."""

from datetime import date
from statistics import fmean
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query
from pydantic import BaseModel

from skadi.catalog.models import Race
from skadi.deps import App, Db
from skadi.season.models import TeamRace
from skadi.season.part import runners_of
from skadi.season.queries import entries
from skadi.social.again import edition, ratings_of
from skadi.social.models import Rating
from skadi.teams.access import Access, Lead

router = APIRouter(prefix="/api/v1/teams/{team_id}/reviews", tags=["social"])


class Review(BaseModel):
    """What the team thinks of a race that is over. No name is in it."""

    race_id: UUID
    # Each section that chose the race has a line, with the same answers.
    entry_id: UUID
    name: str
    start_date: date
    # Empty for a race of the whole team.
    section_id: UUID | None
    # How many people of the team took part.
    runners: int
    # Whether they would come back.
    yes: int
    maybe: int
    no: int
    # Average rating from 1 to 5.
    average: float | None


def _review(entry: TeamRace, race: Race, runners: int, given: list[Rating]) -> Review:
    """Count the answers about one race."""
    values = [row.again for row in given if row.again is not None]
    return Review(
        race_id=race.id,
        entry_id=entry.id,
        name=race.facts.name,
        start_date=race.start_date,
        section_id=entry.section_id,
        runners=runners,
        yes=values.count(2),
        maybe=values.count(1),
        no=values.count(0),
        average=round(fmean(row.overall for row in given), 2) if given else None,
    )


def _order(item: Review) -> tuple[float, float, date, UUID, UUID]:
    """Sort by the wish to come back, then by the rating. A race without answers comes last."""
    answers = item.yes + item.maybe + item.no
    wish = (2 * item.yes + item.maybe) / answers if answers else -1.0
    return -wish, -(item.average or 0.0), item.start_date, item.race_id, item.entry_id


def _shown(access: Access, entry: TeamRace) -> bool:
    """Tell whether an admin decides about a race. Those of the whole team are for all of them."""
    return entry.section_id is None or access.manages(entry.section_id)


@router.get("")
def reviews(
    access: Lead, app: App, db: Db, year: Annotated[int, Query(ge=2000, le=2100)]
) -> list[Review]:
    """List the chosen races of a year that are over, the most wanted first."""
    today, team_id = app.now().date(), access.team.id
    rows = [
        (entry, race)
        for entry, race in entries(db, team_id, date(year, 1, 1), date(year, 12, 31))
        if entry.stage == "selected" and race.start_date < today and _shown(access, entry)
    ]
    races = [race for _, race in rows]
    runners = runners_of(db, team_id, [race.id for race in races])
    given = ratings_of(db, team_id, races)
    found = [
        _review(entry, race, len(runners[race.id]), given.get(edition(race), []))
        for entry, race in rows
    ]
    return sorted(found, key=_order)
