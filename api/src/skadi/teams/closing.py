"""Leave a team without leaving it without an admin."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from skadi.deps import Context
from skadi.errors import ApiError
from skadi.teams.models import Membership, Team
from skadi.teams.queries import lock_team, members_with, oldest_admin, owner_of
from skadi.vault.team_keys import member_left


def hand_over(db: Session, team_id: UUID, user_id: UUID) -> None:
    """Give the team of an owner who leaves to its oldest other admin.

    The caller holds the team lock. Without another admin the owner has to stay.
    """
    team = db.get_one(Team, team_id, populate_existing=True)
    if owner_of(db, team) != user_id:
        return
    others = [row for row in members_with(db, team_id, "admin") if row.user_id != user_id]
    team.owner_id = oldest_admin(others)
    if team.owner_id is None:
        raise ApiError(409, "last_admin", "A equipa precisa de outro administrador primeiro.")


def leave_everything(app: Context, db: Session, user_id: UUID) -> None:
    """Prepare the deletion of an account. A team without other members is deleted."""
    teams = db.scalars(select(Membership.team_id).where(Membership.user_id == user_id))
    for team_id in sorted(teams):
        lock_team(db, team_id)
        if len(members_with(db, team_id)) == 1:
            db.delete(db.get_one(Team, team_id))
        else:
            hand_over(db, team_id, user_id)
            own = db.get_one(Membership, (team_id, user_id))
            member_left(app, db, team_id, user_id, own.role)
    # The account goes next, and a team still names it as its owner until here.
    db.flush()
