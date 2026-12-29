"""The second factor of an account: a code of an authenticator app, or a recovery code."""

import base64
import hashlib
import secrets
from datetime import datetime, timedelta
from uuid import UUID

from sqlalchemy import delete, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from skadi.auth.accounts import check_password
from skadi.auth.models import AuthSession, RecoveryCode, SecondFactor, User
from skadi.auth.one_time import matching_step, new_secret
from skadi.auth.sealing import seal, unseal
from skadi.auth.sessions import close_all
from skadi.auth.throttle import CODE_ACCOUNT, forgive, spend
from skadi.deps import Context
from skadi.errors import ApiError
from skadi.logging import log
from skadi.mailing import queue_mail

_SETUP = timedelta(hours=1)
_RECOVERY_CODES = 10
_RECOVERY_BYTES = 10


def wrong_code(status: int = 403) -> ApiError:
    """Build the reply for a code that does not fit, or that was used before."""
    return ApiError(status, "wrong_code", "O código não está certo. Espera pelo próximo e tenta.")


def is_on(db: Session, user_id: UUID) -> bool:
    """Tell whether an account signs in with a second factor."""
    row = db.get(SecondFactor, user_id, populate_existing=True)
    return row is not None and row.confirmed_at is not None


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
    row, now = _locked(db, user.id), app.now()
    if row is None or row.confirmed_at is not None or row.created_at <= now - _SETUP:
        raise ApiError(409, "no_setup", "Começa outra vez a ligar o segundo fator.")
    if not _fits(app, row, _bare(code)):
        raise wrong_code()
    row.confirmed_at = session.factor_at = now
    close_all(db, user, keep=session)
    queue_mail(db, now, "factor_on", user.id)
    return new_recovery_codes(db, user.id)


def new_recovery_codes(db: Session, user_id: UUID) -> list[str]:
    """Replace the recovery codes. They exist in readable form only in this reply."""
    codes = [
        base64.b32encode(secrets.token_bytes(_RECOVERY_BYTES)).decode()
        for _ in range(_RECOVERY_CODES)
    ]
    db.execute(delete(RecoveryCode).where(RecoveryCode.user_id == user_id))
    db.add_all(RecoveryCode(user_id=user_id, code_hash=_recovery_hash(user_id, c)) for c in codes)
    return ["-".join(c[at : at + 4] for at in range(0, len(c), 4)) for c in codes]


def recovery_left(db: Session, user_id: UUID) -> int:
    """Count the recovery codes that still work."""
    own = select(func.count()).select_from(RecoveryCode).where(RecoveryCode.user_id == user_id)
    return db.scalar(own) or 0


def prove(app: Context, db: Session, user_id: UUID, code: str) -> bool:
    """Tell whether a code is right, and use it up. The lock lets only one request have it."""
    spend(app, db, CODE_ACCOUNT, str(user_id))
    row, bare = _locked(db, user_id), _bare(code)
    if row is None or row.confirmed_at is None:
        return False
    if not _fits(app, row, bare) and not _use_recovery(app, db, user_id, bare):
        log("login_refused", code="wrong_code")
        return False
    forgive(app, db, CODE_ACCOUNT, str(user_id))
    return True


def check_identity(app: Context, db: Session, user: User, password: str, code: str | None) -> None:
    """Ask for the password, and for a code when the account has a factor."""
    check_password(user, password)
    if not is_on(db, user.id):
        return
    if code is None:
        raise ApiError(403, "code_needed", "Escreve também o código da tua aplicação.")
    if not prove(app, db, user.id, code):
        raise wrong_code()


def turn_off(app: Context, db: Session, user_id: UUID, about: str) -> None:
    """Delete the factor with its recovery codes, and take its proof from every session."""
    db.execute(delete(RecoveryCode).where(RecoveryCode.user_id == user_id))
    db.execute(delete(SecondFactor).where(SecondFactor.user_id == user_id))
    db.execute(update(AuthSession).where(AuthSession.user_id == user_id).values(factor_at=None))
    queue_mail(db, app.now(), about, user_id)


def change_keys(app: Context, db: Session, _payload: dict[str, str]) -> None:
    """Encrypt every secret with the new `AUDIT_SECRET`, so the old one is needed only for a day."""
    if not app.settings.audit_secret_previous.get_secret_value():
        return
    for user_id in db.scalars(select(SecondFactor.user_id)).all():
        row = _locked(db, user_id)
        if row is not None:
            _secret(app, row)
        db.commit()


def prune(db: Session, now: datetime) -> None:
    """Delete the setups that nobody finished."""
    unfinished = SecondFactor.confirmed_at.is_(None)
    db.execute(delete(SecondFactor).where(unfinished, SecondFactor.created_at <= now - _SETUP))


def _locked(db: Session, user_id: UUID) -> SecondFactor | None:
    """Return the factor of an account, and let other requests with a code wait."""
    return db.get(SecondFactor, user_id, with_for_update=True, populate_existing=True)


def _bare(code: str) -> str:
    """Drop what people add when they copy a code."""
    return "".join(code.split()).replace("-", "").upper()


def _secret(app: Context, row: SecondFactor) -> bytes | None:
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


def _fits(app: Context, row: SecondFactor, code: str) -> bool:
    """Check a code of the app, and remember its step so that it works once (APP-AUTH-003)."""
    secret = _secret(app, row)
    step = matching_step(secret, code, app.now(), row.last_step) if secret else None
    if step is None:
        return False
    row.last_step = step
    return True


def _recovery_hash(user_id: UUID, code: str) -> bytes:
    """Return the digest of a recovery code. Its 80 random bits cannot be guessed from it."""
    return hashlib.sha256(f"skadi/recovery/1\n{user_id}\n{code}".encode()).digest()


def _use_recovery(app: Context, db: Session, user_id: UUID, code: str) -> bool:
    """Use up a recovery code, and tell the owner by mail."""
    used = db.scalar(
        delete(RecoveryCode)
        .where(RecoveryCode.user_id == user_id)
        .where(RecoveryCode.code_hash == _recovery_hash(user_id, code))
        .returning(RecoveryCode.user_id)
    )
    if used is None:
        return False
    queue_mail(db, app.now(), "recovery_used", user_id)
    return True
