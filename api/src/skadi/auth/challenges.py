"""The time between the right password and the right code. No session exists yet."""

from dataclasses import dataclass
from datetime import datetime, timedelta
from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from skadi.auth.factor import prove, wrong_code
from skadi.auth.models import LoginChallenge, User
from skadi.auth.sessions import Client
from skadi.auth.throttle import CODE_CHALLENGE, spend
from skadi.deps import Context
from skadi.errors import ApiError
from skadi.tokens import digest, new_token

_LIFETIME = timedelta(minutes=5)


@dataclass(frozen=True)
class Proved:
    """Somebody who gave the password and a code, and what the session is for."""

    user: User
    client: Client
    device: str


def _over() -> ApiError:
    """Build the reply for a challenge that is used, too old, or made up."""
    return ApiError(401, "challenge_over", "Passou demasiado tempo. Entra outra vez.")


def ask(app: Context, db: Session, user_id: UUID, client: Client, device: str) -> str:
    """Store a challenge and return its token."""
    token = new_token()
    db.add(
        LoginChallenge(
            user_id=user_id,
            token_hash=digest(app.settings, "challenge", token),
            client=client,
            device=device,
            expires_at=app.now() + _LIFETIME,
        )
    )
    return token


def answer(app: Context, db: Session, token: str, code: str) -> Proved:
    """Return who answers a challenge with a right code. It works once."""
    hashed = digest(app.settings, "challenge", token)
    row = db.scalar(select(LoginChallenge).where(LoginChallenge.token_hash == hashed))
    if row is None or row.expires_at <= app.now():
        raise _over()
    # The limit commits, and another request may delete the row then.
    row_id, user_id, device = row.id, row.user_id, row.device
    client: Client = "mobile" if row.client == "mobile" else "web"
    spend(app, db, CODE_CHALLENGE, str(row_id))
    if not prove(app, db, user_id, code):
        raise wrong_code(401)
    used = db.scalar(
        delete(LoginChallenge).where(LoginChallenge.id == row_id).returning(LoginChallenge.id)
    )
    user = db.get(User, user_id, populate_existing=True)
    if used is None or user is None or user.disabled_at is not None:
        raise _over()
    return Proved(user, client, device)


def prune(db: Session, now: datetime) -> None:
    """Delete the challenges that nobody answered."""
    db.execute(delete(LoginChallenge).where(LoginChallenge.expires_at <= now))
