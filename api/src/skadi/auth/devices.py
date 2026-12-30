"""Browsers that an account knows. A sign-in from a new one is told by mail."""

from datetime import datetime, timedelta
from uuid import UUID

from fastapi import Request, Response
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from skadi.auth.models import AuthSession, KnownDevice
from skadi.config import Settings
from skadi.deps import Context
from skadi.mailing import queue_mail
from skadi.tokens import digest, new_token

_LIFE = timedelta(days=400)


def _cookie_name(settings: Settings, user_id: UUID) -> str:
    """Return the name of the cookie that a browser keeps after signing out.

    Each account has its own, so people who share a browser do not end the cookie of each other.
    """
    prefix = "__Host-skadi-device" if settings.cookie_secure else "skadi-device"
    return f"{prefix}-{digest(settings, 'device-cookie', str(user_id)).hex()[:16]}"


def notice(
    app: Context, db: Session, request: Request, response: Response, session: AuthSession
) -> None:
    """Remember the browser of a new session. Tell the owner when it is a new one.

    The first sign-in of an account needs no mail. A phone has no cookie, so each of its sign-ins
    counts as new.
    """
    now, name = app.now(), _cookie_name(app.settings, session.user_id)
    known = db.get(KnownDevice, _hash(app, session.user_id, request.cookies.get(name, "")))
    if known is not None:
        known.last_seen_at = now
        return
    signed_in_before = db.scalar(
        select(KnownDevice.token_hash).where(KnownDevice.user_id == session.user_id).limit(1)
    )
    # Never a value that the browser sent: somebody else could have put it there.
    token = new_token()
    hashed = _hash(app, session.user_id, token)
    db.add(KnownDevice(token_hash=hashed, user_id=session.user_id, last_seen_at=now))
    if session.client == "web":
        response.set_cookie(
            name,
            token,
            max_age=int(_LIFE.total_seconds()),
            httponly=True,
            secure=app.settings.cookie_secure,
            samesite="strict",
        )
    if signed_in_before is not None:
        queue_mail(db, now, "new_device", session.id)


def _hash(app: Context, user_id: UUID, token: str) -> bytes:
    """Return what is stored of a browser."""
    return digest(app.settings, "device", f"{user_id} {token}")


def prune(db: Session, now: datetime) -> None:
    """Forget browsers after the life of their cookie."""
    db.execute(delete(KnownDevice).where(KnownDevice.last_seen_at <= now - _LIFE))
