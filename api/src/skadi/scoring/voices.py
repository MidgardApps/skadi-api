"""Who wants to go to a race: the votes, and what people said after the last edition."""

from collections import defaultdict
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from skadi.catalog.models import Race
from skadi.scoring.saved import Panel
from skadi.social.models import Rating, Vote
from skadi.teams.models import SectionMember


class Voices:
    """The votes of a team, or of the members of one section. From 0, no, to 2, yes."""

    def __init__(self, db: Session, panel: Panel) -> None:
        """Read everything once."""
        self._votes: defaultdict[UUID, dict[UUID, int]] = defaultdict(dict)
        self._again: defaultdict[str, dict[int, dict[UUID, int]]] = defaultdict(dict)
        votes = select(Vote).where(Vote.team_id == panel.team.id)
        ratings = select(Rating).where(Rating.team_id == panel.team.id, Rating.again.is_not(None))
        if panel.section is not None:
            inside = select(SectionMember.user_id).where(SectionMember.section_id == panel.id)
            votes = votes.where(Vote.user_id.in_(inside))
            ratings = ratings.where(Rating.user_id.in_(inside))
        for vote in db.scalars(votes):
            self._votes[vote.race_id][vote.user_id] = vote.value
        for row in db.scalars(ratings):
            if row.again is not None:
                self._again[row.series_key].setdefault(row.year, {})[row.user_id] = row.again

    def about(self, race: Race) -> list[int]:
        """Return one value for each person: the vote, or else what they said last time."""
        found: dict[UUID, int] = {}
        for year, given in sorted(self._again.get(race.series_key, {}).items()):
            if year < race.start_date.year:
                found |= given
        return list((found | self._votes.get(race.id, {})).values())
