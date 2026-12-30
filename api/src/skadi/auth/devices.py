"""Browsers that an account knows. A sign-in from a new one is told by mail."""

from datetime import datetime, timedelta
from uuid import UUID

from fastapi import Request, Response
from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from skadi.auth.models import AuthSession, KnownDevice
from skadi.config import Settings
from skadi.deps import Context
from skadi.mailing import queue_mail
from skadi.tokens import digest, new_token

_LIFE = timedelta(days=400)


def _cookie_name(settings: Settings) -> str:
    """Return the name of the cookie that a browser keeps after signing out."""
    return "__Host-skadi-device" if settings.cookie_secure else "skadi-device"


def notice(
    app: Context, db: Session, request: Request, response: Response, session: AuthSession
) -> None:
    """Remember the browser of a new session. Tell the owner when it is a new one.

    The first sign-in of an account needs no mail. A phone has no cookie, so each of its sign-ins
    counts as new.
    """
    now, name = app.now(), _cookie_name(app.settings)
    hashed = digest(app.settings, "device", f"{session.user_id} {request.cookies.get(name, '')}")
    known = db.get(KnownDevice, hashed)
    if known is not None:
        known.last_seen_at = now
        return
    signed_in_before = db.scalar(
        select(KnownDevice.token_hash).where(KnownDevice.user_id == session.user_id).limit(1)
    )
    token = _remember(app, db, session.user_id, now, request.cookies.get(name))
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


def _remember(app: Context, db: Session, user_id: UUID, now: datetime, old: str | None) -> str:
    """Store a browser. One that several people use keeps its token."""
    token = old or new_token()
    hashed = digest(app.settings, "device", f"{user_id} {token}")
    row = insert(KnownDevice).values(token_hash=hashed, user_id=user_id, last_seen_at=now)
    # A second click on the button signs in twice at once.
    db.execute(row.on_conflict_do_nothing())
    return token


def prune(db: Session, now: datetime) -> None:
    """Forget browsers after the life of their cookie."""
    db.execute(delete(KnownDevice).where(KnownDevice.last_seen_at <= now - _LIFE))
