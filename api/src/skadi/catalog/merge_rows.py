"""Votes, results, and circuits of the old race that move to the race that survives."""

from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from skadi.circuits.models import RaceCircuit
from skadi.results.models import Result, ResultRefusal
from skadi.social.models import Vote


def move_votes(db: Session, old_race: UUID, new_race: UUID) -> None:
    """Keep the higher vote of a member who voted on both."""
    for vote in db.scalars(select(Vote).where(Vote.race_id == old_race)).all():
        other = db.get(Vote, (vote.team_id, new_race, vote.user_id))
        if other is None:
            db.execute(
                update(Vote)
                .where(
                    Vote.race_id == old_race,
                    Vote.team_id == vote.team_id,
                    Vote.user_id == vote.user_id,
                )
                .values(race_id=new_race)
            )
        else:
            other.value = max(other.value, vote.value)
            db.delete(vote)
    db.flush()
    db.expire_all()


def move_results(db: Session, old_race: UUID, new_race: UUID) -> None:
    """Keep the result of the surviving race when an athlete has one on both, and all refusals."""
    kept = {
        (row.team_id, row.user_id)
        for row in db.scalars(select(Result).where(Result.race_id == new_race))
    }
    for result in db.scalars(select(Result).where(Result.race_id == old_race)).all():
        if (result.team_id, result.user_id) in kept:
            db.delete(result)
        else:
            result.race_id = new_race
    for row in db.scalars(select(ResultRefusal).where(ResultRefusal.race_id == old_race)).all():
        db.merge(ResultRefusal(team_id=row.team_id, user_id=row.user_id, race_id=new_race))
    db.flush()


def move_circuits(db: Session, old_race: UUID, new_race: UUID) -> None:
    """Add the circuits that a team gave the old race. Deleting that race deletes the old rows."""
    for row in db.scalars(select(RaceCircuit).where(RaceCircuit.race_id == old_race)).all():
        db.merge(RaceCircuit(team_id=row.team_id, race_id=new_race, name=row.name))
    db.flush()
