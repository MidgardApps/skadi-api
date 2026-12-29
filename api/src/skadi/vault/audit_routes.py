"""Routes of the audit log."""

from typing import Annotated

from fastapi import APIRouter, Query
from pydantic import BaseModel, Field
from sqlalchemy import select

from skadi.auth.caller import Caller
from skadi.deps import App, Db
from skadi.fields import MAX_NUMBER
from skadi.signing import b64, point
from skadi.vault.audit import lock_athlete
from skadi.vault.handover import current_key, hand_over, handovers
from skadi.vault.models import AuditEntry

router = APIRouter(prefix="/api/v1/me/audit", tags=["vault"])


class AuditLine(BaseModel):
    """One entry as it was signed. Do not parse and write it again before checking."""

    entry: str
    hash: str
    signature: str


class AuditKeyChange(BaseModel):
    """A new signing key, signed with the key before it (protocol 1.1, 7.8)."""

    old_public_key: str
    public_key: str
    from_sequence: int
    signature: str


class AuditPage(BaseModel):
    """Entries after the last one that the device has."""

    public_key: str
    items: list[AuditLine]
    more: bool
    handovers: list[AuditKeyChange] = Field(default_factory=list)


_PAGE = 200


@router.get("")
def audit_log(
    caller: Caller, app: App, db: Db, after: Annotated[int, Query(ge=0, le=MAX_NUMBER)] = 0
) -> AuditPage:
    """Return the next entries of the own log, and every change of the signing key."""
    if app.settings.audit_secret_previous.get_secret_value():
        lock_athlete(db, caller.user.id)
        hand_over(app, db, caller.user.id)
        db.commit()
    rows = db.scalars(
        select(AuditEntry)
        .where(AuditEntry.athlete_id == caller.user.id, AuditEntry.sequence > after)
        .order_by(AuditEntry.sequence)
        .limit(_PAGE + 1)
    ).all()
    return AuditPage(
        public_key=b64(point(current_key(app.settings))),
        items=[
            AuditLine(entry=row.entry, hash=row.hash, signature=row.signature)
            for row in rows[:_PAGE]
        ],
        more=len(rows) > _PAGE,
        handovers=[
            AuditKeyChange(
                old_public_key=row.old_public_key,
                public_key=row.public_key,
                from_sequence=row.from_sequence,
                signature=row.signature,
            )
            for row in handovers(db, caller.user.id)
        ],
    )
