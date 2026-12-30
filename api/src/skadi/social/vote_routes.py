"""Routes of votes."""

from collections import defaultdict
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter
from pydantic import BaseModel, Field
from sqlalchemy import select

from skadi.catalog.queries import get_race
from skadi.deps import Db
from skadi.errors import ApiError
from skadi.fields import Body
from skadi.season.models import TeamRace
from skadi.season.queries import entries_of
from skadi.social.models import Vote
from skadi.teams.access import Access, Member
from skadi.vault.audit import lock_athlete

router = APIRouter(prefix="/api/v1/teams/{team_id}", tags=["social"])


class VoteBody(Body):
    """0 no, 1 maybe, 2 yes. Empty takes the vote back."""

    value: Annotated[int, Field(ge=0, le=2)] | None


class Votes(BaseModel):
    """The votes about one race."""

    race_id: UUID
    yes: int
    maybe: int
    no: int
    mine: int | None


@router.get("/votes")
def votes(access: Member, db: Db) -> list[Votes]:
    """List the races with votes."""
    by_race: defaultdict[UUID, dict[UUID, int]] = defaultdict(dict)
    for row in db.scalars(select(Vote).where(Vote.team_id == access.team.id)):
        by_race[row.race_id][row.user_id] = row.value
    return [_count(race_id, given, access.user.id) for race_id, given in by_race.items()]


def _count(race_id: UUID, given: dict[UUID, int], user_id: UUID) -> Votes:
    """Count the votes about one race."""
    values = list(given.values())
    return Votes(
        race_id=race_id,
        yes=values.count(2),
        maybe=values.count(1),
        no=values.count(0),
        mine=given.get(user_id),
    )


def _check_candidate(access: Access, entries: list[TeamRace]) -> None:
    """Refuse a vote on a race that nobody considers now, or that only others consider."""
    asked = [row.section_id for row in entries if row.stage == "candidate"]
    if not asked:
        raise ApiError(409, "not_candidate", "Esta prova não está em votação.")
    if not any(access.belongs(section_id) for section_id in asked):
        access.require_place(asked[0])


@router.put("/races/{race_id}/vote", status_code=204)
def vote(race_id: UUID, body: VoteBody, access: Member, db: Db) -> None:
    """Vote on a candidate, change the vote, or take it back.

    The candidates of a section are for its members, and the others for the whole team.
    """
    get_race(db, access.team.id, race_id)
    # A second click waits for the first and finds its row.
    lock_athlete(db, access.user.id)
    own = db.get(Vote, (access.team.id, race_id, access.user.id))
    if body.value is not None:
        _check_candidate(access, entries_of(db, access.team.id, race_id))
        db.merge(
            Vote(team_id=access.team.id, race_id=race_id, user_id=access.user.id, value=body.value)
        )
    elif own is not None:
        db.delete(own)
    db.commit()
