"""Routes for athletes: ask for a refund, send its document again, or take it back."""

from uuid import UUID

from fastapi import APIRouter
from sqlalchemy import select

from skadi.auth.caller import Caller
from skadi.deps import App, Db
from skadi.errors import ApiError, not_found
from skadi.notices.notify import notify
from skadi.refunds.documents import DocumentBody, RefundBody
from skadi.refunds.keep import OPEN, drop_documents, put_document
from skadi.refunds.models import Refund
from skadi.refunds.views import RefundView, refund_views
from skadi.season.queries import check_in_season, enrollment_of
from skadi.teams.access import Access, get_member
from skadi.teams.queries import lock_team, members_with
from skadi.vault.target import newest_key

router = APIRouter(prefix="/api/v1/me/refunds", tags=["refunds"])

_RUNS = ("approved", "enrolled", "confirmed")
_OWED = ("pending", "paid_by_athlete")


@router.get("")
def own_refunds(caller: Caller, db: Db) -> list[RefundView]:
    """List the own requests in every team."""
    return refund_views(db, db.scalars(select(Refund).where(Refund.user_id == caller.user.id)))


def _check(db: Db, access: Access, body: RefundBody) -> None:
    """Refuse a request that the team has nothing to pay for, or has already."""
    check_in_season(db, access.team.id, body.race_id)
    row = enrollment_of(db, access.team.id, body.race_id, access.user.id)
    if row is None or row.status not in _RUNS or row.payment not in _OWED:
        raise ApiError(
            409, "nothing_to_refund", "Só podes pedir o reembolso de uma inscrição que pagaste."
        )
    live = select(Refund.id).where(
        Refund.team_id == access.team.id,
        Refund.race_id == body.race_id,
        Refund.user_id == access.user.id,
        Refund.state != "refused",
    )
    if db.scalars(live).first() is not None or db.get(Refund, body.id) is not None:
        raise ApiError(409, "already_asked", "Já pediste este reembolso.")


@router.post("", status_code=201)
def ask_refund(body: RefundBody, caller: Caller, app: App, db: Db) -> RefundView:
    """Ask the team for money back. Only its admins can open the account number."""
    lock_team(db, body.team_id)
    access = get_member(body.team_id, caller, app, db)
    if body.athlete_id != caller.user.id:
        raise not_found()
    _check(db, access, body)
    row = Refund(
        id=body.id,
        team_id=body.team_id,
        user_id=caller.user.id,
        race_id=body.race_id,
        amount_cents=body.amount_cents,
        state="requested",
        reason="",
        created_at=app.now(),
    )
    db.add(row)
    db.flush()
    # Always the key of the team, also for a race of a section that has its own.
    put_document(app, db, row, newest_key(db, body.team_id), body.document)
    admins = {member.user_id for member in members_with(db, body.team_id, "admin")}
    others = sorted(admins - {caller.user.id})
    notify(db, app.now(), others, "refund_requested", body.team_id, body.race_id, str(row.id))
    db.commit()
    return refund_views(db, [row])[0]


def _open_request(db: Db, caller: Caller, refund_id: UUID) -> Refund:
    """Lock the team of an own request that is still open."""
    row = db.get(Refund, refund_id)
    if row is None or row.user_id != caller.user.id:
        raise not_found()
    lock_team(db, row.team_id)
    found = db.get(Refund, refund_id, populate_existing=True)
    if found is None:
        raise not_found()
    if found.state not in OPEN:
        raise ApiError(409, "refund_closed", "Este pedido já está fechado.")
    return found


@router.put("/{refund_id}/document")
def send_document(
    refund_id: UUID, body: DocumentBody, caller: Caller, app: App, db: Db
) -> RefundView:
    """Send the document again, such as after the key of the team changed."""
    row = _open_request(db, caller, refund_id)
    put_document(app, db, row, newest_key(db, row.team_id), body)
    db.commit()
    return refund_views(db, [row])[0]


@router.delete("/{refund_id}", status_code=204)
def take_back(refund_id: UUID, caller: Caller, app: App, db: Db) -> None:
    """Take an open request back, with its document."""
    row = _open_request(db, caller, refund_id)
    drop_documents(app, db, [row], "revoked", caller.user.id)
    db.delete(row)
    db.commit()
