"""The second factor of an account: an authenticator app, passkeys, and recovery codes."""

from uuid import UUID

from sqlalchemy import delete, update
from sqlalchemy.orm import Session

from skadi.auth import passkeys, recovery
from skadi.auth.accounts import check_password
from skadi.auth.factor_app import bare_code, fits, has_app, wrong_code
from skadi.auth.factor_keys import hold, locked
from skadi.auth.models import AuthSession, Passkey, SecondFactor, User
from skadi.auth.passkey_schemas import Proof
from skadi.auth.passkeys import Purpose
from skadi.auth.throttle import CODE_ACCOUNT, forgive, spend
from skadi.deps import Context
from skadi.errors import ApiError
from skadi.logging import log
from skadi.mailing import queue_mail


def wrong_proof(proof: Proof, status: int = 403) -> ApiError:
    """Build the reply for a proof that is not accepted."""
    if proof.passkey is None:
        return wrong_code(status)
    return ApiError(status, "wrong_passkey", "A chave de acesso não foi aceite. Tenta outra vez.")


def methods(db: Session, user_id: UUID) -> list[str]:
    """Return how an account can prove itself after the password. Empty means: not at all."""
    found = ["code"] if has_app(db, user_id) else []
    return [*found, "passkey"] if passkeys.count(db, user_id) else found


def is_on(db: Session, user_id: UUID) -> bool:
    """Tell whether an account signs in with a second factor."""
    return bool(methods(db, user_id))


def prove(app: Context, db: Session, user_id: UUID, proof: Proof, purpose: Purpose) -> bool:
    """Tell whether a proof is right, and use it up. The lock lets only one request have it."""
    spend(app, db, CODE_ACCOUNT, str(user_id))
    hold(db, user_id)
    if proof.passkey is not None:
        right = passkeys.prove(app, db, user_id, purpose, proof.passkey)
    else:
        right = _is_code(app, db, user_id, bare_code(proof.code or ""))
    if not right:
        log("login_refused", code="wrong_code")
        return False
    forgive(app, db, CODE_ACCOUNT, str(user_id))
    return True


def _is_code(app: Context, db: Session, user_id: UUID, bare: str) -> bool:
    """Tell whether this is the code of now, or one of the paper."""
    # A set-up without its first code has a key already, and that key proves nothing yet.
    row = locked(db, user_id)
    if row is not None and row.confirmed_at is not None and fits(app, row, bare):
        return True
    return is_on(db, user_id) and recovery.use(app, db, user_id, bare)


def check_factor(app: Context, db: Session, user_id: UUID, proof: Proof) -> None:
    """Ask for a proof when the account has a factor."""
    if not is_on(db, user_id):
        return
    if proof.code is None and proof.passkey is None:
        raise ApiError(403, "code_needed", "Confirma também com o teu segundo fator.")
    if not prove(app, db, user_id, proof, "confirm"):
        raise wrong_proof(proof)


def check_identity(app: Context, db: Session, user: User, password: str, proof: Proof) -> None:
    """Ask for the password, and for a proof when the account has a factor."""
    check_password(user, password)
    check_factor(app, db, user.id, proof)


def turn_off(app: Context, db: Session, user_id: UUID, about: str) -> None:
    """Delete every method with the recovery codes, and take the proof from every session."""
    recovery.forget(db, user_id)
    passkeys.forget_questions(db, user_id)
    for table in (Passkey, SecondFactor):
        db.execute(delete(table).where(table.user_id == user_id))
    db.execute(update(AuthSession).where(AuthSession.user_id == user_id).values(factor_at=None))
    queue_mail(db, app.now(), about, user_id)
