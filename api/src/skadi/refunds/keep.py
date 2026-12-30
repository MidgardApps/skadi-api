"""Store and delete the sealed documents of refunds, and write it in the log of the athlete.

Whoever changes a request holds the lock of the team. A document changes only under the lock of its
athlete, and athletes are locked by id, as in the vault.
"""

from collections.abc import Iterable
from datetime import datetime, timedelta
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from skadi.deps import Context
from skadi.errors import ApiError
from skadi.notices.notify import notify
from skadi.refunds.documents import DocumentBody
from skadi.refunds.models import Refund, RefundDocument
from skadi.vault.audit import Action, lock_athlete, record
from skadi.vault.drops import event_about
from skadi.vault.models import TeamKey

OPEN = ("requested", "approved")
# A request that nobody closes does not keep its document for ever.
_LONGEST = timedelta(days=180)


def put_document(
    app: Context, db: Session, row: Refund, key: TeamKey | None, body: DocumentBody
) -> None:
    """Store the document of a request in place of the one before."""
    if key is None or key.retired_at is not None or key.version != body.team_key_version:
        raise ApiError(409, "key_changed", "A chave da equipa mudou. Volta a enviar.")
    if not body.sealed.fits(key.kem_public_key):
        title = "Esta página é antiga. Atualiza-a e tenta outra vez."
        raise ApiError(409, "old_protocol", title)
    lock_athlete(db, row.user_id)
    db.merge(
        RefundDocument(
            refund_id=row.id,
            key_version=body.team_key_version,
            fields=sorted(set(body.fields)),
            sealed=body.sealed.model_dump_json(),
            delete_at=app.now() + _LONGEST,
        )
    )
    record(app, db, event_about(row, "shared", sorted(set(body.fields)), row.user_id))


def drop_documents(
    app: Context,
    db: Session,
    refunds: Iterable[Refund],
    action: Action,
    actor_id: UUID | None,
    ended_by: datetime | None = None,
) -> list[Refund]:
    """Delete the documents of some requests. Return the requests that had one.

    With `ended_by`, a document that ends later stays: the athlete sent it before the lock.
    """
    dropped = []
    for row in sorted(refunds, key=lambda refund: (refund.user_id, refund.id)):
        lock_athlete(db, row.user_id)
        document = db.get(RefundDocument, row.id, populate_existing=True)
        if document is None or (ended_by is not None and document.delete_at > ended_by):
            continue
        record(app, db, event_about(row, action, document.fields, actor_id))
        db.delete(document)
        dropped.append(row)
    db.flush()
    return dropped


def refunds_of(db: Session, team_id: UUID, user_id: UUID | None = None) -> list[Refund]:
    """List the requests of a team, or of one athlete in it."""
    found = select(Refund).where(Refund.team_id == team_id)
    if user_id is not None:
        found = found.where(Refund.user_id == user_id)
    return list(db.scalars(found))


def end_refunds(app: Context, db: Session, team_id: UUID, user_id: UUID) -> None:
    """End the open requests of somebody who leaves. The team keeps the amounts that it closed."""
    rows = refunds_of(db, team_id, user_id)
    drop_documents(app, db, rows, "revoked", user_id)
    for row in rows:
        if row.state in OPEN:
            db.delete(row)
    db.flush()


def tell_again(app: Context, db: Session, team_id: UUID, about: str) -> None:
    """Ask for the document of every open request that has none."""
    missing = (
        select(Refund)
        .outerjoin(RefundDocument, RefundDocument.refund_id == Refund.id)
        .where(Refund.team_id == team_id, Refund.state.in_(OPEN))
        .where(RefundDocument.refund_id.is_(None))
        .order_by(Refund.user_id, Refund.id)
    )
    for row in db.scalars(missing).all():
        key = f"{row.id}:{about}"
        notify(db, app.now(), [row.user_id], "refund_again", team_id, row.race_id, key)


def expire_documents(app: Context, db: Session) -> None:
    """Delete the documents that reached their end."""
    now = app.now()
    ended = db.scalars(
        select(Refund)
        .join(RefundDocument, RefundDocument.refund_id == Refund.id)
        .where(RefundDocument.delete_at <= now)
    ).all()
    for row in drop_documents(app, db, ended, "expired", None, ended_by=now):
        if row.state in OPEN:
            tell_again(app, db, row.team_id, now.isoformat())
