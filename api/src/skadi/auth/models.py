"""Tables of accounts and sessions."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    ForeignKey,
    Index,
    UniqueConstraint,
    false,
    text,
    true,
)
from sqlalchemy.orm import Mapped, mapped_column

from skadi.models import Base, Email, Key, UserRef


class User(Base):
    """An account. It holds an alias, never a legal name. Without a chosen one, it has a label."""

    __tablename__ = "users"
    # Two people without a name never share a label.
    __table_args__ = (
        Index("uq_users_label", "alias", unique=True, postgresql_where=text("NOT alias_chosen")),
    )

    id: Mapped[Key]
    email: Mapped[Email] = mapped_column(unique=True)
    alias: Mapped[str]
    # False while the alias is a neutral label. Accounts from before 1.8.0 chose theirs.
    alias_chosen: Mapped[bool] = mapped_column(server_default=true())
    password_hash: Mapped[str | None]
    created_at: Mapped[datetime]
    email_verified_at: Mapped[datetime | None]
    disabled_at: Mapped[datetime | None]
    # The operator of the server gives it. It counts only while registration is closed.
    may_create_teams: Mapped[bool] = mapped_column(default=False, server_default=false())
    # Runs the app: accounts, invitations, and the model. It opens nothing of a team. Only a command
    # on the server gives it.
    app_admin: Mapped[bool] = mapped_column(default=False, server_default=false())


class ExternalIdentity(Base):
    """An account at an OpenID Connect provider. No route uses it yet."""

    __tablename__ = "external_identities"
    __table_args__ = (UniqueConstraint("issuer", "subject"),)

    id: Mapped[Key]
    user_id: Mapped[UserRef]
    issuer: Mapped[str]
    subject: Mapped[str]


class AuthSession(Base):
    """A signed-in browser or phone. The raw tokens are never stored."""

    __tablename__ = "auth_sessions"
    __table_args__ = (CheckConstraint("client in ('web', 'mobile')", name="client"),)

    id: Mapped[Key]
    user_id: Mapped[UserRef]
    client: Mapped[str]
    device: Mapped[str]
    # Session cookie of a browser, or the current access token of a phone.
    token_hash: Mapped[bytes] = mapped_column(unique=True)
    token_expires_at: Mapped[datetime]
    expires_at: Mapped[datetime]
    created_at: Mapped[datetime]
    last_seen_at: Mapped[datetime]
    # When this session gave a code of the second factor.
    factor_at: Mapped[datetime | None]


class KnownDevice(Base):
    """A browser that signed in before, or a mark that the account did. A new one gets a mail."""

    __tablename__ = "known_devices"

    token_hash: Mapped[bytes] = mapped_column(primary_key=True)
    user_id: Mapped[UserRef]
    last_seen_at: Mapped[datetime]


class RefreshToken(Base):
    """A refresh token of a phone. Used ones stay, so a second use is noticed."""

    __tablename__ = "refresh_tokens"

    token_hash: Mapped[bytes] = mapped_column(primary_key=True)
    session_id: Mapped[UUID] = mapped_column(
        ForeignKey("auth_sessions.id", ondelete="CASCADE"), index=True
    )
    used_at: Mapped[datetime | None]


class MailToken(Base):
    """A pending link in a mail. The token is derived from the id, so it is not stored."""

    __tablename__ = "mail_tokens"
    __table_args__ = (CheckConstraint("purpose in ('verify', 'reset')", name="purpose"),)

    id: Mapped[Key]
    user_id: Mapped[UserRef]
    purpose: Mapped[str]
    expires_at: Mapped[datetime]


class SecondFactor(Base):
    """The key of an authenticator app. It counts after its first code."""

    __tablename__ = "second_factors"

    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    # Encrypted with a key that is derived from `AUDIT_SECRET`.
    sealed: Mapped[bytes]
    created_at: Mapped[datetime]
    confirmed_at: Mapped[datetime | None]
    # The time step of the last code, so that no code works twice.
    last_step: Mapped[int] = mapped_column(BigInteger)


class RecoveryCode(Base):
    """A code for somebody without the phone. The row goes when the code is used."""

    __tablename__ = "recovery_codes"

    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    code_hash: Mapped[bytes] = mapped_column(primary_key=True)


class LoginChallenge(Base):
    """A right password that waits for a code."""

    __tablename__ = "login_challenges"
    __table_args__ = (CheckConstraint("client in ('web', 'mobile')", name="client"),)

    id: Mapped[Key]
    user_id: Mapped[UserRef]
    token_hash: Mapped[bytes] = mapped_column(unique=True)
    client: Mapped[str]
    device: Mapped[str]
    expires_at: Mapped[datetime]


class Passkey(Base):
    """A passkey as a second factor. The one that opens the vault is another one."""

    __tablename__ = "passkeys"

    id: Mapped[Key]
    user_id: Mapped[UserRef]
    credential_id: Mapped[bytes] = mapped_column(unique=True)
    # The id and the public key, in the form of the protocol.
    credential: Mapped[bytes]
    # How often the key signed, to notice a copy.
    counter: Mapped[int] = mapped_column(BigInteger)
    name: Mapped[str]
    created_at: Mapped[datetime]
    last_used_at: Mapped[datetime | None]


class PasskeyChallenge(Base):
    """A question that waits for a passkey. Only its digest is stored, and it works once."""

    __tablename__ = "passkey_challenges"
    __table_args__ = (CheckConstraint("purpose in ('add', 'login', 'confirm')", name="purpose"),)

    digest: Mapped[bytes] = mapped_column(primary_key=True)
    user_id: Mapped[UserRef]
    purpose: Mapped[str]
    expires_at: Mapped[datetime]


class Throttle(Base):
    """Attempts in the current window of one key. The key is a digest."""

    __tablename__ = "throttles"

    key: Mapped[bytes] = mapped_column(primary_key=True)
    resets_at: Mapped[datetime] = mapped_column(index=True)
    attempts: Mapped[int]
