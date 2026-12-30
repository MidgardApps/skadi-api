"""Routes of accounts and sessions."""

from fastapi import APIRouter, Request, Response

from skadi.auth import accounts, challenges, devices, factor
from skadi.auth.caller import Caller, clear_cookie, set_cookie
from skadi.auth.passkey_schemas import PasskeyOptions, Proof
from skadi.auth.refresh import rotate
from skadi.auth.schemas import (
    Confirmation,
    Login,
    LoginChallengeOnly,
    LoginCode,
    LoginPasskey,
    Refresh,
    Registration,
    SignedIn,
    Tokens,
)
from skadi.auth.sessions import ACCESS, Opened, open_session
from skadi.auth.throttle import (
    LOGIN_IP,
    LOGIN_PAIR,
    LOGIN_PAIR_HOUR,
    caller_address,
    forgive,
    spend,
    spend_mail,
)
from skadi.deps import App, Db
from skadi.errors import NOTHING, ApiError

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])


def _tokens(opened: Opened) -> Tokens | None:
    """Return the tokens of a phone."""
    if opened.refresh is None:
        return None
    seconds = int(ACCESS.total_seconds())
    return Tokens(access_token=opened.token, refresh_token=opened.refresh, expires_in=seconds)


@router.post("/register", status_code=202, responses=NOTHING)
def register(body: Registration, request: Request, app: App, db: Db) -> None:
    """Create an account. The reply is the same when the address already has one."""
    if not app.settings.registration_open:
        raise ApiError(403, "registration_closed", "Precisas de um convite de uma equipa.")
    spend_mail(request, app, db, body.email)
    accounts.register(app, db, body.email, body.alias, body.password)
    db.commit()


@router.post("/verify", status_code=204)
def verify(body: Confirmation, app: App, db: Db) -> None:
    """Prove an address with the token of a mail, and choose the password of the account."""
    accounts.verify(app, db, body.token, body.password)
    db.commit()


@router.post("/login")
def login(body: Login, request: Request, response: Response, app: App, db: Db) -> SignedIn:
    """Sign in. An account with a second factor gets a challenge and no session."""
    caller = caller_address(request, app.settings)
    pair = f"{body.email} {caller}"
    spend(app, db, LOGIN_IP, caller)
    spend(app, db, LOGIN_PAIR_HOUR, pair)
    spend(app, db, LOGIN_PAIR, pair)
    user = accounts.sign_in(app, db, body.email, body.password)
    forgive(app, db, LOGIN_PAIR, pair)
    forgive(app, db, LOGIN_PAIR_HOUR, pair)
    methods = factor.methods(db, user.id)
    if methods:
        challenge = challenges.ask(app, db, user.id, body.client, body.device)
        db.commit()
        return SignedIn(tokens=None, challenge=challenge, methods=methods)
    opened = open_session(app, db, user, body.client, body.device)
    return _welcome(app, db, request, response, opened)


@router.post("/login/code")
def login_code(body: LoginCode, request: Request, response: Response, app: App, db: Db) -> SignedIn:
    """Finish a sign-in with a code of the second factor."""
    return _finish(body.challenge, Proof(code=body.code), request, response, app, db)


@router.post("/login/passkey/options")
def login_passkey_options(
    body: LoginChallengeOnly, request: Request, app: App, db: Db
) -> PasskeyOptions:
    """Return what a browser needs to ask a passkey of the account that gave its password."""
    spend(app, db, LOGIN_IP, caller_address(request, app.settings))
    found = challenges.passkey_options(app, db, body.challenge)
    db.commit()
    return found


@router.post("/login/passkey")
def login_passkey(
    body: LoginPasskey, request: Request, response: Response, app: App, db: Db
) -> SignedIn:
    """Finish a sign-in with a passkey."""
    return _finish(body.challenge, Proof(passkey=body.passkey), request, response, app, db)


def _finish(
    challenge: str, proof: Proof, request: Request, response: Response, app: App, db: Db
) -> SignedIn:
    """Open the session of a sign-in with a second factor."""
    spend(app, db, LOGIN_IP, caller_address(request, app.settings))
    proved = challenges.answer(app, db, challenge, proof)
    opened = open_session(app, db, proved.user, proved.client, proved.device, proved=True)
    return _welcome(app, db, request, response, opened)


def _welcome(app: App, db: Db, request: Request, response: Response, opened: Opened) -> SignedIn:
    """Give a browser its cookie, or a phone its tokens."""
    devices.notice(app, db, request, response, opened.session)
    db.commit()
    if opened.refresh is None:
        set_cookie(response, app.settings, opened.token)
    return SignedIn(tokens=_tokens(opened))


@router.post("/refresh")
def refresh(body: Refresh, app: App, db: Db) -> Tokens:
    """Exchange the refresh token of a phone for new tokens."""
    opened = rotate(app, db, body.refresh_token)
    tokens = _tokens(opened) if opened else None
    if tokens is None:
        raise ApiError(401, "unauthenticated", "Inicia sessão para continuar.")
    db.commit()
    return tokens


@router.post("/logout", status_code=204)
def logout(caller: Caller, response: Response, app: App, db: Db) -> None:
    """End this session."""
    db.delete(caller.session)
    db.commit()
    clear_cookie(response, app.settings)
