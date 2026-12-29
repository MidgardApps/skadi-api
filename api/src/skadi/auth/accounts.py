"""Create accounts, check passwords, and follow mail links."""

from datetime import timedelta
from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from skadi.auth.labels import set_alias
from skadi.auth.models import AuthSession, MailToken, User
from skadi.auth.passwords import hash_password, password_matches
from skadi.auth.sessions import close_all
from skadi.auth.throttle import MAIL_ADDRESS, within
from skadi.config import Settings
from skadi.deps import Context
from skadi.errors import ApiError
from skadi.logging import log
from skadi.mailing import queue_mail, queue_token_mail
from skadi.tokens import read_link_token

_LIFETIME = {"verify": timedelta(hours=48), "reset": timedelta(hours=1)}


def find_user(db: Session, email: str) -> User | None:
    """Return the account of an address."""
    return db.scalar(select(User).where(User.email == email))


def create_user(app: Context, db: Session, email: str, alias: str | None, password: str) -> User:
    """Store a new account that has not proved its address."""
    user = User(email=email, password_hash=hash_password(password), created_at=app.now())
    set_alias(db, user, alias)
    db.add(user)
    db.flush()
    return user


def send_link(app: Context, db: Session, user: User, purpose: str) -> None:
    """Queue a mail with a new link. Older links of the same kind stop working."""
    now = app.now()
    db.execute(delete(MailToken).where(MailToken.user_id == user.id, MailToken.purpose == purpose))
    token = MailToken(user_id=user.id, purpose=purpose, expires_at=now + _LIFETIME[purpose])
    db.add(token)
    db.flush()
    queue_token_mail(db, now, token)


def register(app: Context, db: Session, email: str, alias: str | None, password: str) -> None:
    """Create an account, or tell its owner by mail that it already exists.

    Nobody has proved the address yet, so the password counts only when `verify` gets one too.
    """
    user = find_user(db, email)
    if user is None:
        try:
            with db.begin_nested():
                user = create_user(app, db, email, alias, password)
        except IntegrityError:
            # Another request created the account after the look above.
            user = find_user(db, email)
    else:
        # Takes the time of a new account, so the reply does not tell the two cases apart.
        hash_password(password)
    if user is None:
        raise ApiError(503, "busy", "O serviço está ocupado. Tenta daqui a pouco.", retry_after=5)
    if user.email_verified_at is None:
        send_link(app, db, user, "verify")
    else:
        queue_mail(db, app.now(), "exists", user.id)


def may_create_teams(settings: Settings, user: User) -> bool:
    """Tell whether somebody may create a team. Where everybody can sign up, everybody may."""
    return settings.registration_open or user.may_create_teams


def sign_in(app: Context, db: Session, email: str, password: str) -> User:
    """Return the account when the password is right."""
    user = find_user(db, email)
    if not password_matches(user.password_hash if user else None, password) or user is None:
        # The same line for a missing account, so the log does not tell which addresses exist.
        log("login_refused", code="invalid_credentials")
        raise ApiError(401, "invalid_credentials", "O e-mail ou a palavra-passe não estão certos.")
    if user.disabled_at is not None:
        raise ApiError(403, "disabled", "Esta conta está desativada.")
    if user.email_verified_at is None:
        if within(app, db, MAIL_ADDRESS, user.email):
            send_link(app, db, user, "verify")
            db.commit()
        raise ApiError(
            403, "email_not_verified", "Confirma o teu e-mail com a última ligação que enviámos."
        )
    return user


def use_link(app: Context, db: Session, purpose: str, token: str) -> User:
    """Return the owner of a mail link and make the link useless."""
    row_id = read_link_token(app.settings, purpose, token)
    owner = row_id and db.scalar(
        delete(MailToken)
        .where(MailToken.id == row_id, MailToken.purpose == purpose)
        .where(MailToken.expires_at > app.now())
        .returning(MailToken.user_id)
    )
    user = db.get(User, owner) if isinstance(owner, UUID) else None
    if user is None:
        raise ApiError(400, "invalid_link", "Esta ligação já não é válida. Pede uma nova.")
    return user


def verify(app: Context, db: Session, token: str, password: str | None) -> None:
    """Mark the address of an account as proved, with the password that its owner chooses now.

    Whoever registered the address may be a stranger. So the password of the registration never
    survives, and without a new one the owner asks for a reset.
    """
    user = use_link(app, db, "verify", token)
    claim(app, db, user, password)


def claim(app: Context, db: Session, user: User, password: str | None) -> None:
    """Give an account to the person who proved its address."""
    user.password_hash = hash_password(password) if password else None
    user.email_verified_at = user.email_verified_at or app.now()
    # An older link would clear or replace the password that was just chosen.
    db.execute(delete(MailToken).where(MailToken.user_id == user.id))


def reset_password(app: Context, db: Session, token: str, password: str) -> None:
    """Set a password from a mail link and end every session. The vault is not involved."""
    user = use_link(app, db, "reset", token)
    claim(app, db, user, password)
    close_all(db, user)
    queue_mail(db, app.now(), "password_changed", user.id)


def change_password(
    app: Context, db: Session, user: User, session: AuthSession, current: str, password: str
) -> None:
    """Set a new password and end the other sessions."""
    check_password(user, current)
    user.password_hash = hash_password(password)
    close_all(db, user, keep=session)
    queue_mail(db, app.now(), "password_changed", user.id)


def check_password(user: User, password: str) -> None:
    """Ask for the password again before a sensitive change."""
    if not password_matches(user.password_hash, password):
        raise ApiError(403, "wrong_password", "A palavra-passe atual não está certa.")
