"""The passkeys of an account, as a second factor next to its password."""

from datetime import datetime, timedelta
from typing import Literal
from uuid import UUID

from fido2.utils import websafe_encode
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from skadi.auth.models import Passkey, PasskeyChallenge
from skadi.auth.passkey_schemas import NewPasskey, PasskeyOptions, PasskeyProof, PasskeySetup
from skadi.auth.webauthn import (
    ALGORITHMS,
    challenge_in,
    raw,
    read_new,
    read_proof,
    rp_id,
    user_handle,
)
from skadi.deps import Context
from skadi.errors import ApiError
from skadi.logging import log
from skadi.tokens import digest, new_token

# An answer to one kind of question is no answer to another one.
type Purpose = Literal["add", "login", "confirm"]

_LIFETIME = timedelta(minutes=5)
_MOST = 10


def count(db: Session, user_id: UUID) -> int:
    """Count the passkeys of an account."""
    own = select(func.count()).select_from(Passkey).where(Passkey.user_id == user_id)
    return db.scalar(own) or 0


def of(db: Session, user_id: UUID) -> list[Passkey]:
    """List the passkeys of an account, the oldest first."""
    own = select(Passkey).where(Passkey.user_id == user_id)
    return list(db.scalars(own.order_by(Passkey.created_at, Passkey.id)))


def _challenge(app: Context, db: Session, user_id: UUID, purpose: Purpose) -> str:
    """Store the digest of a new challenge, and return the challenge."""
    challenge = new_token()
    db.add(
        PasskeyChallenge(
            digest=digest(app.settings, "passkey", challenge),
            user_id=user_id,
            purpose=purpose,
            expires_at=app.now() + _LIFETIME,
        )
    )
    return challenge


def _names(db: Session, user_id: UUID) -> list[str]:
    """Return the names by which a browser finds the passkeys."""
    return [websafe_encode(row.credential_id) for row in of(db, user_id)]


def options(app: Context, db: Session, user_id: UUID, purpose: Purpose) -> PasskeyOptions:
    """Ask the passkeys of an account for a signature."""
    names = _names(db, user_id)
    if not names:
        raise ApiError(409, "no_passkey", "Esta conta não tem chaves de acesso.")
    return PasskeyOptions(
        challenge=_challenge(app, db, user_id, purpose),
        rp_id=rp_id(app.settings),
        credential_ids=names,
    )


def setup(app: Context, db: Session, user_id: UUID) -> PasskeySetup:
    """Ask a device for a new passkey."""
    if count(db, user_id) >= _MOST:
        raise ApiError(409, "too_many", "Já tens o máximo de chaves de acesso.")
    return PasskeySetup(
        challenge=_challenge(app, db, user_id, "add"),
        rp_id=rp_id(app.settings),
        credential_ids=_names(db, user_id),
        user_handle=user_handle(user_id),
        algorithms=list(ALGORITHMS),
    )


def _take(app: Context, db: Session, user_id: UUID, purpose: Purpose, client_data: str) -> str:
    """Use up the challenge that somebody answers. Nothing for one that is not open."""
    challenge = challenge_in(client_data)
    row = db.scalar(
        delete(PasskeyChallenge)
        .where(PasskeyChallenge.digest == digest(app.settings, "passkey", challenge))
        .where(PasskeyChallenge.user_id == user_id, PasskeyChallenge.purpose == purpose)
        .where(PasskeyChallenge.expires_at > app.now())
        .returning(PasskeyChallenge.digest)
    )
    return challenge if row is not None else ""


def add(app: Context, db: Session, user_id: UUID, made: NewPasskey) -> None:
    """Store a passkey that a device made for this account just now."""
    challenge = _take(app, db, user_id, "add", made.client_data)
    signed = read_new(app.settings, challenge, made) if challenge else None
    if signed is None:
        raise ApiError(422, "passkey_refused", "Não foi possível ligar esta chave de acesso.")
    same = select(Passkey.id).where(Passkey.credential_id == signed.credential_id)
    if db.scalar(same) is not None:
        raise ApiError(409, "passkey_known", "Esta chave de acesso já está ligada.")
    db.add(
        Passkey(
            user_id=user_id,
            credential_id=signed.credential_id,
            credential=signed.credential,
            counter=signed.counter,
            name=made.name,
            created_at=app.now(),
        )
    )
    db.flush()


def prove(app: Context, db: Session, user_id: UUID, purpose: Purpose, proof: PasskeyProof) -> bool:
    """Tell whether a passkey of the account answered an open question."""
    challenge = _take(app, db, user_id, purpose, proof.client_data)
    row = db.scalar(
        select(Passkey)
        .where(Passkey.user_id == user_id)
        .where(Passkey.credential_id == raw(proof.credential_id))
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if not challenge or row is None:
        return False
    counter = read_proof(app.settings, challenge, row.credential, proof)
    if counter is None or not _grows(row.counter, counter):
        return False
    row.counter, row.last_used_at = counter, app.now()
    return True


def _grows(before: int, after: int) -> bool:
    """Tell whether a counter went on. A smaller one means that somebody copied the key.

    Passkeys that a cloud copies between devices always say 0.
    """
    fits = after > before or before == after == 0
    if not fits:
        log("passkey_refused", code="counter")
    return fits


def forget_questions(db: Session, user_id: UUID) -> None:
    """Close every open question of an account."""
    db.execute(delete(PasskeyChallenge).where(PasskeyChallenge.user_id == user_id))


def prune(db: Session, now: datetime) -> None:
    """Delete the questions that nobody answered."""
    db.execute(delete(PasskeyChallenge).where(PasskeyChallenge.expires_at <= now))
