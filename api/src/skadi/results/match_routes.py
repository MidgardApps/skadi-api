"""Routes to answer a match or to delete a result."""

from uuid import UUID

from fastapi import APIRouter

from skadi.deps import Db
from skadi.errors import not_found
from skadi.results.models import Result, ResultRefusal
from skadi.season.queries import sections_of
from skadi.teams.access import Access, Member
from skadi.teams.models import Membership
from skadi.teams.queries import lock_team

router = APIRouter(prefix="/api/v1/teams/{team_id}/results", tags=["results"])


def _reach(db: Db, access: Access, result_id: UUID) -> Result:
    """Return a result that the caller may change: their own, or one of a race they decide about."""
    row = db.get(Result, result_id)
    if row is None or row.team_id != access.team.id:
        raise not_found()
    if row.user_id != access.user.id and not access.manages_one(
        sections_of(db, row.team_id, row.race_id)
    ):
        raise not_found()
    return row


@router.post("/{result_id}/confirm", status_code=204)
def confirm(result_id: UUID, access: Member, db: Db) -> None:
    """Say that a match is right."""
    _reach(db, access, result_id).confirmed = True
    db.commit()


@router.delete("/{result_id}", status_code=204)
def delete_result(result_id: UUID, access: Member, db: Db) -> None:
    """Delete a result, or say that a match is wrong. The lists do not bring it back."""
    lock_team(db, access.team.id)
    row = _reach(db, access, result_id)
    # Whoever left the team is not looked for any more.
    if db.get(Membership, (row.team_id, row.user_id)) is not None:
        db.merge(ResultRefusal(team_id=row.team_id, user_id=row.user_id, race_id=row.race_id))
    db.delete(row)
    db.commit()
