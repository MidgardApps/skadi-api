"""Routes for the admins of a team: read, open, and decide refunds."""

from datetime import UTC, datetime
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Query
from pydantic import BaseModel
from sqlalchemy import or_, select

from skadi.deps import App, Db
from skadi.errors import ApiError, not_found
from skadi.fields import Body, Line
from skadi.notices.notify import notify
from skadi.refunds.close import check_step, close_refund
from skadi.refunds.documents import SealedFile
from skadi.refunds.keep import OPEN
from skadi.refunds.models import Refund, RefundDocument
from skadi.refunds.views import RefundView, refund_views
from skadi.teams.access import Admin
from skadi.teams.queries import lock_team
from skadi.vault.audit import lock_athlete, record
from skadi.vault.drops import event_about

router = APIRouter(prefix="/api/v1/teams/{team_id}/refunds", tags=["refunds"])


class Decision(Body):
    """The next state. A refusal needs a reason, which the athlete reads."""

    state: Literal["approved", "paid", "refused"]
    reason: Line | None = None


class OpenedDocument(BaseModel):
    """The sealed document, with everything that its encryption authenticates."""

    id: UUID
    team_id: UUID
    team_key_version: int
    athlete_id: UUID
    amount_cents: int
    fields: list[str]
    sealed: SealedFile


def _of_team(db: Db, team_id: UUID, refund_id: UUID) -> Refund:
    """Lock the team, and return one of its requests."""
    lock_team(db, team_id)
    row = db.get(Refund, refund_id, populate_existing=True)
    if row is None or row.team_id != team_id:
        raise not_found()
    return row


@router.get("")
def refunds(
    access: Admin, db: Db, year: Annotated[int, Query(ge=2000, le=2100)]
) -> list[RefundView]:
    """List the open requests, and the ones that were closed in a year."""
    first, last = datetime(year, 1, 1, tzinfo=UTC), datetime(year + 1, 1, 1, tzinfo=UTC)
    closed = (Refund.closed_at >= first) & (Refund.closed_at < last)
    found = select(Refund).where(
        Refund.team_id == access.team.id, or_(Refund.state.in_(OPEN), closed)
    )
    return refund_views(db, db.scalars(found))


@router.post("/{refund_id}/open")
def open_document(refund_id: UUID, access: Admin, app: App, db: Db) -> OpenedDocument:
    """Send the sealed document to an admin. The log of the athlete says who got it."""
    row = _of_team(db, access.team.id, refund_id)
    lock_athlete(db, row.user_id)
    document = db.get(RefundDocument, refund_id, populate_existing=True)
    if document is None or document.delete_at <= app.now():
        raise ApiError(409, "no_document", "O atleta tem de voltar a enviar os dados.")
    record(app, db, event_about(row, "opened", document.fields, access.user.id))
    db.commit()
    return OpenedDocument(
        id=row.id,
        team_id=row.team_id,
        team_key_version=document.key_version,
        athlete_id=row.user_id,
        amount_cents=row.amount_cents,
        fields=document.fields,
        sealed=SealedFile.model_validate_json(document.sealed),
    )


@router.put("/{refund_id}/state")
def decide_refund(refund_id: UUID, body: Decision, access: Admin, app: App, db: Db) -> RefundView:
    """Approve, pay, or refuse a request, and tell the athlete."""
    row = _of_team(db, access.team.id, refund_id)
    check_step(row, body.state, body.reason)
    now = app.now()
    row.state, row.reason = body.state, body.reason or ""
    if body.state not in OPEN:
        close_refund(db, row, now)
    about = str(row.id)
    notify(db, now, [row.user_id], f"refund_{body.state}", row.team_id, row.race_id, about)
    db.commit()
    return refund_views(db, [row])[0]
