"""The second factor of an account: a code of an authenticator app, or a recovery code."""

from uuid import UUID

from sqlalchemy import delete, update
from sqlalchemy.orm import Session

from skadi.auth import recovery
from skadi.auth.accounts import check_password
from skadi.auth.factor_keys import locked, reveal
from skadi.auth.models import AuthSession, SecondFactor, User
from skadi.auth.one_time import matching_step
from skadi.auth.throttle import CODE_ACCOUNT, forgive, spend
from skadi.deps import Context
from skadi.errors import ApiError
from skadi.logging import log
from skadi.mailing import queue_mail


def wrong_code(status: int = 403) -> ApiError:
    """Build the reply for a code that does not fit, or that was used before."""
    return ApiError(status, "wrong_code", "O código não está certo. Espera pelo próximo e tenta.")


def is_on(db: Session, user_id: UUID) -> bool:
    """Tell whether an account signs in with a second factor."""
    row = db.get(SecondFactor, user_id, populate_existing=True)
    return row is not None and row.confirmed_at is not None


def prove(app: Context, db: Session, user_id: UUID, code: str) -> bool:
    """Tell whether a code is right, and use it up. The lock lets only one request have it."""
    spend(app, db, CODE_ACCOUNT, str(user_id))
    row, bare = locked(db, user_id), bare_code(code)
    if row is None or row.confirmed_at is None:
        return False
    if not fits(app, row, bare) and not recovery.use(app, db, user_id, bare):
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
    recovery.forget(db, user_id)
    db.execute(delete(SecondFactor).where(SecondFactor.user_id == user_id))
    db.execute(update(AuthSession).where(AuthSession.user_id == user_id).values(factor_at=None))
    queue_mail(db, app.now(), about, user_id)


def bare_code(code: str) -> str:
    """Drop what people add when they copy a code."""
    return "".join(code.split()).replace("-", "").upper()


def fits(app: Context, row: SecondFactor, code: str) -> bool:
    """Check a code of the app, and remember its step so that it works once (APP-AUTH-003)."""
    secret = reveal(app, row)
    step = matching_step(secret, code, app.now(), row.last_step) if secret else None
    if step is None:
        return False
    row.last_step = step
    return True
