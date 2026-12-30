"""The order in which an enrollment moves."""

from sqlalchemy.orm import Session

from skadi.catalog.models import Race
from skadi.deps import Context
from skadi.errors import ApiError
from skadi.notices.notify import notify
from skadi.season.ledger import take_quote
from skadi.season.models import Enrollment, TeamRace
from skadi.season.queries import check_goes_once
from skadi.teams.access import Access
from skadi.vault.drops import close

_NEXT = {
    "interested": {"approved", "cancelled"},
    "approved": {"interested", "enrolled", "cancelled"},
    "enrolled": {"approved", "confirmed", "cancelled"},
    "confirmed": {"enrolled", "cancelled"},
    "cancelled": {"interested"},
}


def _check_step(db: Session, row: Enrollment, status: str) -> None:
    """Refuse a state that does not follow, and a second enrollment for the race."""
    if status not in _NEXT[row.status]:
        raise ApiError(409, "wrong_order", "Esta inscrição não pode passar para esse estado.")
    if row.status == "cancelled":
        check_goes_once(db, db.get_one(TeamRace, row.team_race_id), row.user_id)


def move(
    app: Context, db: Session, access: Access, race: Race, row: Enrollment, status: str
) -> None:
    """Take an enrollment one step further and tell the athlete."""
    if status == row.status:
        return
    _check_step(db, row, status)
    now, team_id, actor_id = app.now(), access.team.id, access.user.id
    if status in ("approved", "enrolled") and row.actual_price_cents is None:
        take_quote(row, race.facts, now)
    row.status, row.updated_at = status, now
    if status in ("enrolled", "cancelled"):
        close(app, db, row.id, "enrolled" if status == "enrolled" else "revoked", actor_id)
    if status != "interested":
        notify(db, now, [row.user_id], status, team_id, race.id, now.isoformat())
