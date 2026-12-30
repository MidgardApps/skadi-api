"""Turn the second factor of an account on, and change its methods."""

from datetime import datetime, timedelta
from uuid import UUID

from sqlalchemy import delete
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from skadi.auth import passkeys, recovery
from skadi.auth.factor import is_on, turn_off
from skadi.auth.factor_app import bare_code, fits, has_app, wrong_code
from skadi.auth.factor_keys import hold, locked
from skadi.auth.models import AuthSession, Passkey, SecondFactor, User
from skadi.auth.one_time import new_secret
from skadi.auth.passkey_schemas import NewPasskey
from skadi.auth.sealing import seal
from skadi.auth.sessions import close_all
from skadi.deps import Context
from skadi.errors import ApiError, not_found
from skadi.mailing import queue_mail

_SETUP = timedelta(hours=1)


def check_free(db: Session, user_id: UUID) -> None:
    """Refuse a second authenticator app."""
    if has_app(db, user_id):
        raise ApiError(409, "factor_exists", "O segundo fator já está ligado.")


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
    hold(db, user.id)
    row, now = locked(db, user.id), app.now()
    if row is None or row.confirmed_at is not None or row.created_at <= now - _SETUP:
        raise ApiError(409, "no_setup", "Começa outra vez a ligar o segundo fator.")
    if not fits(app, row, bare_code(code)):
        raise wrong_code()
    first = not is_on(db, user.id)
    row.confirmed_at = now
    return _added(app, db, user, session, first=first)


def add_passkey(
    app: Context, db: Session, user: User, session: AuthSession, made: NewPasskey
) -> list[str]:
    """Store a passkey. As the first method, it does the same as the first code of an app."""
    hold(db, user.id)
    first = not is_on(db, user.id)
    passkeys.add(app, db, user.id, made)
    return _added(app, db, user, session, first=first)


def _added(
    app: Context, db: Session, user: User, session: AuthSession, *, first: bool
) -> list[str]:
    """Return the recovery codes for the first method, and end other sessions. Always tell it."""
    queue_mail(db, app.now(), "factor_on" if first else "factor_changed", user.id)
    if not first:
        return []
    session.factor_at = app.now()
    close_all(db, user, keep=session)
    # Whoever started another setup before the factor was on gave no proof for it.
    passkeys.forget_questions(db, user.id)
    db.execute(
        delete(SecondFactor).where(
            SecondFactor.user_id == user.id, SecondFactor.confirmed_at.is_(None)
        )
    )
    return recovery.renew(db, user.id)


def _removed(app: Context, db: Session, user_id: UUID) -> None:
    """Tell it. Without another method, the factor is off."""
    if is_on(db, user_id):
        queue_mail(db, app.now(), "factor_changed", user_id)
    else:
        turn_off(app, db, user_id, "factor_off")


def remove_app(app: Context, db: Session, user_id: UUID) -> None:
    """Take the authenticator app away. Passkeys stay."""
    hold(db, user_id)
    if has_app(db, user_id):
        db.execute(delete(SecondFactor).where(SecondFactor.user_id == user_id))
        _removed(app, db, user_id)


def remove_passkey(app: Context, db: Session, user_id: UUID, passkey_id: UUID) -> None:
    """Take a passkey away. The other methods stay."""
    hold(db, user_id)
    own = delete(Passkey).where(Passkey.user_id == user_id, Passkey.id == passkey_id)
    if db.scalar(own.returning(Passkey.id)) is None:
        raise not_found()
    _removed(app, db, user_id)


def prune(db: Session, now: datetime) -> None:
    """Delete the setups that nobody finished."""
    unfinished = SecondFactor.confirmed_at.is_(None)
    db.execute(delete(SecondFactor).where(unfinished, SecondFactor.created_at <= now - _SETUP))
