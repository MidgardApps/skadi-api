"""End what somebody shares, and what they can read, when they leave a team."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from skadi.deps import Context
from skadi.refunds.keep import end_refunds
from skadi.season.models import Enrollment, TeamRace
from skadi.vault.drops import close
from skadi.vault.ending import lock_sharers, member_ended


def member_left(app: Context, db: Session, team_id: UUID, user_id: UUID, role: str) -> None:
    """End what a former member shares, and what a former admin can read."""
    lock_sharers(db, team_id, user_id)
    rows = db.scalars(
        select(Enrollment)
        .join(TeamRace, TeamRace.id == Enrollment.team_race_id)
        .where(TeamRace.team_id == team_id, Enrollment.user_id == user_id)
        .where(Enrollment.status.in_(("interested", "approved")))
    )
    for row in rows:
        close(app, db, row.id, "revoked", user_id)
        row.status = "cancelled"
    end_refunds(app, db, team_id, user_id)
    member_ended(app, db, team_id, user_id, role)
