"""The encrypted key of an authenticator app."""

from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from skadi.auth.models import SecondFactor
from skadi.auth.sealing import seal, unseal
from skadi.deps import Context
from skadi.logging import log


def hold(db: Session, user_id: UUID) -> None:
    """Let everything about the second factor of one account wait for each other.

    Only one of two requests then adds the first method, or takes the last one away. It comes before
    the lock of any method. The row of the account would not do: a request can take the lock of a
    team after its proof, and with a team the account comes second.
    """
    key = func.hashtextextended(f"skadi/factor\n{user_id}", 0)
    db.execute(select(func.pg_advisory_xact_lock(key)))


def locked(db: Session, user_id: UUID) -> SecondFactor | None:
    """Return the factor of an account, and let other requests with a code wait."""
    return db.get(SecondFactor, user_id, with_for_update=True, populate_existing=True)


def reveal(app: Context, row: SecondFactor) -> bytes | None:
    """Decrypt the secret. One of before a change of `AUDIT_SECRET` gets the new key."""
    current, previous = app.settings.audit_secret, app.settings.audit_secret_previous
    secret = unseal(current, row.user_id, row.sealed)
    if secret is None and previous.get_secret_value():
        secret = unseal(previous, row.user_id, row.sealed)
        if secret is not None:
            row.sealed = seal(current, row.user_id, secret)
    if secret is None:
        # The recovery codes still work, because they need no setting.
        log("factor_unreadable", code="audit_secret")
    return secret


def change_keys(app: Context, db: Session, _payload: dict[str, str]) -> None:
    """Encrypt every secret with the new `AUDIT_SECRET`, so the old one is needed only for a day."""
    if not app.settings.audit_secret_previous.get_secret_value():
        return
    for user_id in db.scalars(select(SecondFactor.user_id)).all():
        row = locked(db, user_id)
        if row is not None:
            reveal(app, row)
        db.commit()
