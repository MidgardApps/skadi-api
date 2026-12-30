"""Routes about the signed-in account."""

from uuid import UUID

from fastapi import APIRouter, Response
from sqlalchemy import select

from skadi.auth import factor
from skadi.auth.accounts import may_create_teams
from skadi.auth.caller import Caller, clear_cookie
from skadi.auth.labels import set_alias
from skadi.auth.models import AuthSession, User
from skadi.auth.schemas import AccountChange, Identity, Me, SessionView
from skadi.auth.sessions import csrf_token, has_rights
from skadi.auth.throttle import (
    LOGIN_PAIR,
    spend,
)
from skadi.deps import App, Db
from skadi.errors import not_found
from skadi.teams.closing import leave_everything
from skadi.teams.queries import teams_of

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])


@router.get("/me")
def me(caller: Caller, app: App, db: Db) -> Me:
    """Return the signed-in account."""
    return _me(caller.user, caller.session, app, db)


def _me(user: User, session: AuthSession, app: App, db: Db) -> Me:
    """Describe an account to its owner."""
    return Me(
        id=user.id,
        email=user.email,
        alias=user.alias,
        alias_chosen=user.alias_chosen,
        teams=teams_of(db, user.id, has_rights(app.settings, session)),
        may_create_teams=may_create_teams(app.settings, user),
        app_admin=user.app_admin,
        csrf_token=csrf_token(app.settings, session),
    )


@router.patch("/me")
def change_me(body: AccountChange, caller: Caller, app: App, db: Db) -> Me:
    """Change the alias, or take it back and get a label."""
    set_alias(db, caller.user, body.alias)
    db.commit()
    return _me(caller.user, caller.session, app, db)


@router.post("/me/delete", status_code=204)
def delete_me(body: Identity, caller: Caller, response: Response, app: App, db: Db) -> None:
    """Delete the account and everything that belongs to it."""
    spend(app, db, LOGIN_PAIR, str(caller.user.id))
    factor.check_identity(app, db, caller.user, body.password, body.code)
    leave_everything(app, db, caller.user.id)
    db.delete(caller.user)
    db.commit()
    clear_cookie(response, app.settings)


@router.get("/sessions")
def sessions(caller: Caller, db: Db) -> list[SessionView]:
    """List where this account is signed in."""
    rows = db.scalars(
        select(AuthSession)
        .where(AuthSession.user_id == caller.user.id)
        .order_by(AuthSession.last_seen_at.desc())
    )
    return [
        SessionView(
            id=row.id,
            device=row.device,
            client=row.client,
            created_at=row.created_at,
            last_seen_at=row.last_seen_at,
            current=row.id == caller.session.id,
        )
        for row in rows
    ]


@router.delete("/sessions/{session_id}", status_code=204)
def close_session(session_id: UUID, caller: Caller, db: Db) -> None:
    """End one session of this account."""
    row = db.get(AuthSession, session_id)
    if row is None or row.user_id != caller.user.id:
        raise not_found()
    db.delete(row)
    db.commit()
