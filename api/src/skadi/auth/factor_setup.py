"""Turn the second factor of an account on."""

from datetime import datetime, timedelta

from sqlalchemy import delete
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from skadi.auth import recovery
from skadi.auth.factor import bare_code, fits, wrong_code
from skadi.auth.factor_keys import locked
from skadi.auth.models import AuthSession, SecondFactor, User
from skadi.auth.one_time import new_secret
from skadi.auth.sealing import seal
from skadi.auth.sessions import close_all
from skadi.deps import Context
from skadi.errors import ApiError
from skadi.mailing import queue_mail

_SETUP = timedelta(hours=1)


def begin(app: Context, db: Session, user: User) -> bytes:
    """Store a new secret that counts only after its first code. It replaces an unfinished one."""
    secret, now = new_secret(), app.now()
    values = {
        "sealed": seal(app.settings.audit_secret, user.id, secret),
        "created_at": now,
        "last_step": 0,
    }
    stored = db.scalar(
        insert(SecondFactor)
        .values(user_id=user.id, **values)
        .on_conflict_do_update(
            index_elements=[SecondFactor.user_id],
            set_=values,
            where=SecondFactor.confirmed_at.is_(None),
        )
        .returning(SecondFactor.user_id)
    )
    if stored is None:
        raise ApiError(409, "factor_exists", "O segundo fator já está ligado.")
    return secret


def confirm(app: Context, db: Session, user: User, session: AuthSession, code: str) -> list[str]:
    """Turn the factor on with its first code. Return the recovery codes, and end other sessions."""
    row, now = locked(db, user.id), app.now()
    if row is None or row.confirmed_at is not None or row.created_at <= now - _SETUP:
        raise ApiError(409, "no_setup", "Começa outra vez a ligar o segundo fator.")
    if not fits(app, row, bare_code(code)):
        raise wrong_code()
    row.confirmed_at = session.factor_at = now
    close_all(db, user, keep=session)
    queue_mail(db, now, "factor_on", user.id)
    return recovery.renew(db, user.id)


def prune(db: Session, now: datetime) -> None:
    """Delete the setups that nobody finished."""
    unfinished = SecondFactor.confirmed_at.is_(None)
    db.execute(delete(SecondFactor).where(unfinished, SecondFactor.created_at <= now - _SETUP))
