"""The order of the states of a refund, and what follows when an admin closes one."""

from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from skadi.errors import ApiError
from skadi.refunds.models import Refund, RefundDocument
from skadi.season.queries import find_entry, own_enrollment

# The team can check a payment for a month.
_AFTER_CLOSING = timedelta(days=30)
_NEXT = {"requested": {"approved", "refused"}, "approved": {"paid", "refused"}}


def check_step(row: Refund, state: str, reason: str | None) -> None:
    """Refuse a state that does not follow, and a refusal that does not say why."""
    if state not in _NEXT.get(row.state, set()):
        raise ApiError(409, "wrong_order", "Este pedido não pode passar para esse estado.")
    if (state == "refused") != (reason is not None):
        raise ApiError(422, "reason_missing", "Diz ao atleta porque recusas, e só nesse caso.")


def _settle(db: Session, row: Refund) -> None:
    """Write what the team paid into the costs of the season."""
    entry = find_entry(db, row.team_id, row.race_id)
    enrollment = own_enrollment(db, entry, row.user_id) if entry else None
    if enrollment is not None:
        enrollment.payment = "reimbursed"
        enrollment.team_share_cents, enrollment.team_share_fixed = row.amount_cents, True


def close_refund(db: Session, row: Refund, now: datetime) -> None:
    """Close a request. Its document goes a month later, or earlier when it ends before that."""
    row.closed_at = now
    document = db.get(RefundDocument, row.id)
    if document is not None:
        document.delete_at = min(document.delete_at, now + _AFTER_CLOSING)
    if row.state == "paid":
        _settle(db, row)
