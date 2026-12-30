"""What an app admin, or a command on the server, does with an account."""

import secrets
from uuid import UUID

from sqlalchemy.orm import Session

from skadi.admin.access import note
from skadi.auth import accounts
from skadi.auth.models import User
from skadi.auth.sessions import close_all
from skadi.deps import Context


def invite(
    app: Context, db: Session, admin: UUID | None, email: str, alias: str | None = None
) -> bool:
    """Create an account and queue the mail with its link. Its owner chooses the password there.

    The person has no team yet, so a new account may create one. Return whether it is a new one.
    """
    accounts.register(app, db, email, alias, secrets.token_urlsafe(24))
    user = accounts.find_user(db, email)
    if user is None or user.email_verified_at is not None:
        return False
    user.may_create_teams = True
    note(app, db, admin, "invited", user.id)
    return True


def block(app: Context, db: Session, admin: UUID | None, user: User) -> None:
    """Disable an account and end its sessions. Its teams and data stay."""
    user.disabled_at = user.disabled_at or app.now()
    close_all(db, user)
    note(app, db, admin, "blocked", user.id)


def unblock(app: Context, db: Session, admin: UUID | None, user: User) -> None:
    """Let an account sign in again."""
    user.disabled_at = None
    note(app, db, admin, "unblocked", user.id)


def allow_teams(app: Context, db: Session, admin: UUID | None, user: User, allowed: bool) -> None:
    """Let somebody create teams, or take it back. The teams that exist stay."""
    user.may_create_teams = allowed
    note(app, db, admin, "teams_allowed" if allowed else "teams_denied", user.id)


def send_password_link(app: Context, db: Session, admin: UUID | None, user: User) -> None:
    """Send the owner a link for a new password, or one to confirm a new account."""
    accounts.send_link(app, db, user, "reset" if user.email_verified_at else "verify")
    note(app, db, admin, "password_link", user.id)
