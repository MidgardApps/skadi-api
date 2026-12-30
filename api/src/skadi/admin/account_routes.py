"""Routes for app admins that change an account."""

from uuid import UUID

from fastapi import APIRouter

from skadi.admin import people
from skadi.admin.access import AppAdmin, confirm
from skadi.auth.accounts import find_user
from skadi.auth.models import User
from skadi.auth.schemas import Identity
from skadi.auth.throttle import INVITE_ADDRESS, INVITE_SENDER, spend
from skadi.deps import App, Db
from skadi.errors import NOTHING, ApiError, not_found
from skadi.fields import Address, Line

router = APIRouter(prefix="/api/v1/admin", tags=["admin"])


class NewAccount(Identity):
    """Who may join without a team, and create one."""

    email: Address
    alias: Line | None = None


class TeamPermission(Identity):
    """Whether somebody may create teams."""

    allowed: bool


def _reach(db: Db, user_id: UUID) -> User:
    """Return an account that an app admin may change. Another app admin needs the server."""
    user = db.get(User, user_id, with_for_update=True)
    if user is None:
        raise not_found()
    if user.app_admin:
        title = "A conta de um administrador da aplicação só se muda no servidor."
        raise ApiError(403, "app_admin", title)
    return user


@router.post("/accounts", status_code=202, responses=NOTHING)
def invite_account(body: NewAccount, caller: AppAdmin, app: App, db: Db) -> None:
    """Invite somebody who will create a team."""
    confirm(app, db, caller, body)
    spend(app, db, INVITE_SENDER, str(caller.user.id))
    spend(app, db, INVITE_ADDRESS, body.email)
    user = find_user(db, body.email)
    if user is not None and user.email_verified_at is not None:
        raise ApiError(409, "account_exists", "Já existe uma conta com este e-mail.")
    people.invite(app, db, caller.user.id, body.email, body.alias)
    db.commit()


@router.post("/accounts/{user_id}/block", status_code=204)
def block(user_id: UUID, body: Identity, caller: AppAdmin, app: App, db: Db) -> None:
    """Disable an account and end its sessions."""
    confirm(app, db, caller, body)
    people.block(app, db, caller.user.id, _reach(db, user_id))
    db.commit()


@router.post("/accounts/{user_id}/unblock", status_code=204)
def unblock(user_id: UUID, body: Identity, caller: AppAdmin, app: App, db: Db) -> None:
    """Let an account sign in again."""
    confirm(app, db, caller, body)
    people.unblock(app, db, caller.user.id, _reach(db, user_id))
    db.commit()


@router.put("/accounts/{user_id}/teams", status_code=204)
def allow_teams(user_id: UUID, body: TeamPermission, caller: AppAdmin, app: App, db: Db) -> None:
    """Let somebody create teams, or take it back."""
    confirm(app, db, caller, body)
    people.allow_teams(app, db, caller.user.id, _reach(db, user_id), body.allowed)
    db.commit()


@router.post("/accounts/{user_id}/password-link", status_code=202, responses=NOTHING)
def password_link(user_id: UUID, caller: AppAdmin, app: App, db: Db) -> None:
    """Send the owner a link by mail. The admin sees neither the link nor the password."""
    user = _reach(db, user_id)
    if user.disabled_at is not None:
        raise ApiError(409, "blocked", "Esta conta está bloqueada.")
    spend(app, db, INVITE_ADDRESS, user.email)
    people.send_password_link(app, db, caller.user.id, _reach(db, user_id))
    db.commit()
