"""What people said after a race: whether they would come back, with their rating."""

from collections import defaultdict
from collections.abc import Iterable
from datetime import date
from uuid import UUID

from sqlalchemy import select, tuple_
from sqlalchemy.orm import Session

from skadi.catalog.models import Race
from skadi.season.part import runners_of
from skadi.social.models import Rating

type Edition = tuple[str, int]


def edition(race: Race) -> Edition:
    """Name the edition that a rating is about."""
    return race.series_key, race.start_date.year


def ratings_of(db: Session, team_id: UUID, races: Iterable[Race]) -> dict[Edition, list[Rating]]:
    """Return the ratings of some races by edition."""
    wanted = [edition(race) for race in races]
    found: defaultdict[Edition, list[Rating]] = defaultdict(list)
    query = select(Rating).where(
        Rating.team_id == team_id, tuple_(Rating.series_key, Rating.year).in_(wanted)
    )
    for row in db.scalars(query):
        found[row.series_key, row.year].append(row)
    return found


def unanswered(db: Session, team_id: UUID, races: list[Race], today: date) -> dict[UUID, set[UUID]]:
    """Return for each race that is over who took part and has not said yet."""
    over = [race for race in races if race.start_date < today]
    if not over:
        return {}
    runners = runners_of(db, team_id, [race.id for race in over])
    given = ratings_of(db, team_id, over)
    return {
        race.id: runners[race.id]
        - {row.user_id for row in given.get(edition(race), []) if row.again is not None}
        for race in over
    }
