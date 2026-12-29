"""Invite people and let them in."""

from collections.abc import Sequence
from datetime import datetime, timedelta
from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from skadi.auth.accounts import claim, create_user, find_user
from skadi.auth.labels import set_alias
from skadi.auth.models import User
from skadi.deps import Context
from skadi.errors import ApiError
from skadi.jobs.queue import mail_statuses
from skadi.mailing import queue_mail
from skadi.teams.models import Invitation, Membership
from skadi.teams.queries import Role
from skadi.tokens import read_link_token

_LIFETIME = timedelta(days=14)
_KEEP = timedelta(days=30)
# What the queue says about the mail. The worker gives up after six attempts, in about three hours.
_STATES = {"queued": "sending", "running": "sending", "done": "sent", "dead": "failed"}


def invite(app: Context, db: Session, team_id: UUID, email: str, role: Role) -> Invitation:
    """Send an invitation. A new one for the same address replaces the old one."""
    user = find_user(db, email)
    if user is not None and db.get(Membership, (team_id, user.id)) is not None:
        raise ApiError(409, "already_member", "Esta pessoa já está na equipa.")
    db.execute(delete(Invitation).where(Invitation.team_id == team_id, Invitation.email == email))
    row = Invitation(team_id=team_id, email=email, role=role, expires_at=app.now() + _LIFETIME)
    db.add(row)
    db.flush()
    queue_mail(db, app.now(), "invite", row.id)
    return row


def states(db: Session, now: datetime, rows: Sequence[Invitation]) -> dict[UUID, str]:
    """Say for each invitation whether its mail left, and whether its time is over."""
    mails = mail_statuses(db, "invite", [row.id for row in rows])
    return {
        row.id: "expired" if row.expires_at <= now else _STATES[mails.get(row.id, "done")]
        for row in rows
    }


def prune(db: Session, now: datetime) -> None:
    """Delete invitations with their addresses, a month after their end."""
    db.execute(delete(Invitation).where(Invitation.expires_at < now - _KEEP))


def open_invitation(app: Context, db: Session, token: str) -> Invitation:
    """Return the invitation of a link."""
    row_id = read_link_token(app.settings, "invite", token)
    row = row_id and db.scalar(select(Invitation).where(Invitation.id == row_id).with_for_update())
    if not isinstance(row, Invitation) or row.expires_at <= app.now():
        raise ApiError(400, "invalid_link", "Este convite já não é válido. Pede um novo.")
    return row


def join(app: Context, db: Session, row: Invitation, user: User) -> None:
    """Turn an invitation into a membership."""
    if row.email.casefold() != user.email.casefold():
        raise ApiError(403, "other_address", "Este convite é para outro endereço de e-mail.")
    if db.get(Membership, (row.team_id, user.id)) is None:
        db.add(Membership(team_id=row.team_id, user_id=user.id, role=row.role, joined_at=app.now()))
    db.delete(row)


def join_as_new(
    app: Context, db: Session, row: Invitation, alias: str | None, password: str
) -> User:
    """Create the account of an invited address. The link already proved the address.

    An account that nobody confirmed may come from a stranger, so the invited person takes it over.
    """
    user = find_user(db, row.email)
    if user is None:
        user = create_user(app, db, row.email, alias, password)
        user.email_verified_at = app.now()
    elif user.email_verified_at is None:
        set_alias(db, user, alias)
        claim(app, db, user, password)
    else:
        raise ApiError(409, "account_exists", "Já tens conta. Entra para aceitares o convite.")
    join(app, db, row, user)
    return user
