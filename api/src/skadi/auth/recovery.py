"""Recovery codes: ten codes on paper for somebody who lost the phone."""

import base64
import hashlib
import secrets
from uuid import UUID

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from skadi.auth.models import RecoveryCode
from skadi.deps import Context
from skadi.mailing import queue_mail

_CODES = 10
_BYTES = 10


def renew(db: Session, user_id: UUID) -> list[str]:
    """Replace the recovery codes. They exist in readable form only in this reply."""
    codes = [base64.b32encode(secrets.token_bytes(_BYTES)).decode() for _ in range(_CODES)]
    forget(db, user_id)
    db.add_all(RecoveryCode(user_id=user_id, code_hash=_hash(user_id, c)) for c in codes)
    return ["-".join(c[at : at + 4] for at in range(0, len(c), 4)) for c in codes]


def forget(db: Session, user_id: UUID) -> None:
    """Delete every recovery code of an account."""
    db.execute(delete(RecoveryCode).where(RecoveryCode.user_id == user_id))


def left(db: Session, user_id: UUID) -> int:
    """Count the recovery codes that still work."""
    own = select(func.count()).select_from(RecoveryCode).where(RecoveryCode.user_id == user_id)
    return db.scalar(own) or 0


def use(app: Context, db: Session, user_id: UUID, code: str) -> bool:
    """Use up a recovery code, and tell the owner by mail."""
    used = db.scalar(
        delete(RecoveryCode)
        .where(RecoveryCode.user_id == user_id)
        .where(RecoveryCode.code_hash == _hash(user_id, code))
        .returning(RecoveryCode.user_id)
    )
    if used is None:
        return False
    queue_mail(db, app.now(), "recovery_used", user_id)
    return True


def _hash(user_id: UUID, code: str) -> bytes:
    """Return the digest of a recovery code. Its 80 random bits cannot be guessed from it."""
    return hashlib.sha256(f"skadi/recovery/1\n{user_id}\n{code}".encode()).digest()
