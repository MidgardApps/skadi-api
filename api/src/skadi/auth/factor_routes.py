"""Routes of the second factor of the signed-in account."""

from fastapi import APIRouter

from skadi.auth import accounts, factor, factor_setup, passkeys, recovery
from skadi.auth.caller import Caller
from skadi.auth.factor_app import has_app, wrong_code
from skadi.auth.one_time import as_text, setup_address
from skadi.auth.passkey_schemas import PasskeyView
from skadi.auth.schemas import (
    CodeOnly,
    FactorSetup,
    FactorView,
    Identity,
    RecoveryCodes,
)
from skadi.auth.throttle import LOGIN_PAIR, spend
from skadi.deps import App, Db

router = APIRouter(prefix="/api/v1/auth/factor", tags=["auth"])


@router.get("")
def factor_state(caller: Caller, db: Db) -> FactorView:
    """Tell which methods the account has, and how many recovery codes are left."""
    keys = passkeys.of(db, caller.user.id)
    app = has_app(db, caller.user.id)
    return FactorView(
        on=app or bool(keys),
        recovery_codes_left=recovery.left(db, caller.user.id),
        app=app,
        passkeys=[
            PasskeyView(
                id=row.id, name=row.name, created_at=row.created_at, last_used_at=row.last_used_at
            )
            for row in keys
        ],
    )


@router.post("/setup")
def set_up(body: Identity, caller: Caller, app: App, db: Db) -> FactorSetup:
    """Return a new key for an authenticator app. It counts only after its first code.

    An account with a passkey also proves itself with it.
    """
    spend(app, db, LOGIN_PAIR, str(caller.user.id))
    accounts.check_password(caller.user, body.password)
    factor_setup.check_free(db, caller.user.id)
    factor.check_factor(app, db, caller.user.id, body)
    secret = factor_setup.begin(app, db, caller.user)
    db.commit()
    return FactorSetup(key=as_text(secret), address=setup_address(secret, caller.user.email))


@router.post("/confirm")
def confirm(body: CodeOnly, caller: Caller, app: App, db: Db) -> RecoveryCodes:
    """Turn the second factor on with the first code. The other sessions end."""
    codes = factor_setup.confirm(app, db, caller.user, caller.session, body.code)
    db.commit()
    return RecoveryCodes(codes=codes)


@router.post("/recovery-codes")
def renew_codes(body: Identity, caller: Caller, app: App, db: Db) -> RecoveryCodes:
    """Replace the recovery codes."""
    spend(app, db, LOGIN_PAIR, str(caller.user.id))
    factor.check_identity(app, db, caller.user, body.password, body)
    if not factor.is_on(db, caller.user.id):
        raise wrong_code()
    codes = recovery.renew(db, caller.user.id)
    db.commit()
    return RecoveryCodes(codes=codes)


@router.post("/off", status_code=204)
def turn_off(body: Identity, caller: Caller, app: App, db: Db) -> None:
    """Turn the second factor off."""
    spend(app, db, LOGIN_PAIR, str(caller.user.id))
    factor.check_identity(app, db, caller.user, body.password, body)
    if factor.is_on(db, caller.user.id):
        factor.turn_off(app, db, caller.user.id, "factor_off")
        db.commit()


@router.post("/app/remove", status_code=204)
def remove_app(body: Identity, caller: Caller, app: App, db: Db) -> None:
    """Take the authenticator app away. Without a passkey, the second factor is off."""
    spend(app, db, LOGIN_PAIR, str(caller.user.id))
    factor.check_identity(app, db, caller.user, body.password, body)
    factor_setup.remove_app(app, db, caller.user.id)
    db.commit()
