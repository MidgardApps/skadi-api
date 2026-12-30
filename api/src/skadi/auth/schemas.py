"""Requests and replies of the account routes."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel

from skadi.auth.passkey_schemas import PasskeyProof, PasskeyView, Proof
from skadi.fields import Address, Body, Code, Line, Password, Secret
from skadi.teams.queries import TeamSummary


class Registration(Body):
    """A new account. Without an alias it gets a neutral label, such as "Atleta 48213"."""

    email: Address
    alias: Line | None = None
    password: Password


class Login(Body):
    """Credentials. A phone asks for tokens, a browser gets a cookie."""

    email: Address
    password: Secret
    client: Literal["web", "mobile"] = "web"
    device: Line = "Navegador"


class Confirmation(Body):
    """The token of a confirmation mail, and the password of the new account.

    Without a password the account has none, and its owner asks for a new one by mail.
    """

    token: Secret
    password: Password | None = None


class AddressOnly(Body):
    """An address that asks for a mail."""

    email: Address


class NewPassword(Body):
    """A new password, allowed by a mail link."""

    token: Secret
    password: Password


class PasswordChange(Body):
    """A new password, allowed by the current one."""

    current: Secret
    password: Password


class PasswordOnly(Body):
    """The current password, as a confirmation."""

    password: Secret


class Identity(PasswordOnly, Proof):
    """The current password, and a proof when the account has a second factor."""


class CodeOnly(Body):
    """The first code of an authenticator app."""

    code: Code


class LoginCode(Body):
    """The second step of a sign-in: the challenge of the first step, and a code."""

    challenge: Secret
    code: Code


class LoginChallengeOnly(Body):
    """The challenge of the first step of a sign-in."""

    challenge: Secret


class LoginPasskey(LoginChallengeOnly):
    """The second step of a sign-in with a passkey."""

    passkey: PasskeyProof


class Refresh(Body):
    """The refresh token of a phone."""

    refresh_token: Secret


class AccountChange(Body):
    """What people may change about themselves. Null takes the alias back."""

    alias: Line | None


class Tokens(BaseModel):
    """Tokens of a phone. Each refresh token works once."""

    access_token: str
    refresh_token: str
    expires_in: int


class SignedIn(BaseModel):
    """Result of a sign-in. A browser gets no tokens."""

    tokens: Tokens | None
    # With a second factor nobody is signed in yet. `POST /auth/login/code` takes this and a code,
    # and `POST /auth/login/passkey` this and the answer of a passkey.
    challenge: str | None = None
    # `code` and `passkey`. A recovery code works with both. The list can grow.
    methods: list[str] = []


class FactorView(BaseModel):
    """The second factor of the signed-in account."""

    on: bool
    recovery_codes_left: int
    # Whether an authenticator app is set up.
    app: bool
    passkeys: list[PasskeyView]


class FactorSetup(BaseModel):
    """A new key for an authenticator app: as text, and as the address of the picture."""

    key: str
    address: str


class RecoveryCodes(BaseModel):
    """Codes for somebody without the phone. Each works once, and they are shown only here.

    Empty for an account that has its codes already.
    """

    codes: list[str]


class Me(BaseModel):
    """The signed-in account."""

    id: UUID
    email: str
    alias: str
    # False while the alias is only a label.
    alias_chosen: bool
    teams: list[TeamSummary]
    may_create_teams: bool
    # Runs the app. The pages of `/admin` also need a session with a second factor.
    app_admin: bool
    # Browsers send it as X-CSRF-Token with every change.
    csrf_token: str


class SessionView(BaseModel):
    """A signed-in browser or phone."""

    id: UUID
    device: str
    client: str
    created_at: datetime
    last_seen_at: datetime
    current: bool
