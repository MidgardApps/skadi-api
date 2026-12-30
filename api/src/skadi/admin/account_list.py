"""The list of accounts for app admins."""

from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query
from pydantic import BaseModel
from sqlalchemy import ColumnElement, func, or_, select

from skadi.admin.access import AppAdmin
from skadi.auth.models import AuthSession, Passkey, SecondFactor, User
from skadi.deps import Db

router = APIRouter(prefix="/api/v1/admin", tags=["admin"])

_MOST = 200


class AccountView(BaseModel):
    """An account as an app admin sees it."""

    id: UUID
    email: str
    alias: str
    # active, blocked, or unconfirmed. The last one has not opened the link of its first mail.
    state: str
    may_create_teams: bool
    app_admin: bool
    second_factor: bool
    created_at: datetime
    # The last use of a session that is still open.
    last_seen_at: datetime | None


class AccountPage(BaseModel):
    """The first accounts that fit a search, and how many there are."""

    accounts: list[AccountView]
    total: int


def _state(user: User) -> str:
    """Say whether an account can sign in."""
    if user.disabled_at is not None:
        return "blocked"
    return "active" if user.email_verified_at else "unconfirmed"


def _fitting(words: str) -> list[ColumnElement[bool]]:
    """Look for a text in the address and in the name."""
    if not words.strip():
        return []
    text = words.strip()
    return [
        or_(
            User.email.icontains(text, autoescape=True), User.alias.icontains(text, autoescape=True)
        )
    ]


@router.get("/accounts")
def accounts(
    _caller: AppAdmin, db: Db, q: Annotated[str, Query(max_length=100)] = ""
) -> AccountPage:
    """List accounts by address."""
    seen = select(func.max(AuthSession.last_seen_at)).where(AuthSession.user_id == User.id)
    has_app = select(SecondFactor.user_id).where(
        SecondFactor.user_id == User.id, SecondFactor.confirmed_at.is_not(None)
    )
    has_passkey = select(Passkey.user_id).where(Passkey.user_id == User.id)
    rows = db.execute(
        select(User, seen.scalar_subquery(), or_(has_app.exists(), has_passkey.exists()))
        .where(*_fitting(q))
        .order_by(User.email)
        .limit(_MOST)
    )
    shown = [
        AccountView(
            id=user.id,
            email=user.email,
            alias=user.alias,
            state=_state(user),
            may_create_teams=user.may_create_teams,
            app_admin=user.app_admin,
            second_factor=factor,
            created_at=user.created_at,
            last_seen_at=last_seen,
        )
        for user, last_seen, factor in rows
    ]
    total = db.scalar(select(func.count()).select_from(User).where(*_fitting(q)))
    return AccountPage(accounts=shown, total=total or 0)
