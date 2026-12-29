"""Routes of the second factor of the signed-in account."""

from fastapi import APIRouter

from skadi.auth import accounts, factor, factor_setup, recovery
from skadi.auth.caller import Caller
from skadi.auth.one_time import as_text, setup_address
from skadi.auth.schemas import (
    CodeOnly,
    FactorSetup,
    FactorView,
    Identity,
    PasswordOnly,
    RecoveryCodes,
)
from skadi.auth.throttle import LOGIN_PAIR, spend
from skadi.deps import App, Db

router = APIRouter(prefix="/api/v1/auth/factor", tags=["auth"])


@router.get("")
def factor_state(caller: Caller, db: Db) -> FactorView:
    """Tell whether the second factor is on, and how many recovery codes are left."""
    on = factor.is_on(db, caller.user.id)
    return FactorView(on=on, recovery_codes_left=recovery.left(db, caller.user.id))


@router.post("/setup")
def set_up(body: PasswordOnly, caller: Caller, app: App, db: Db) -> FactorSetup:
    """Return a new key for an authenticator app. It counts only after its first code."""
    spend(app, db, LOGIN_PAIR, str(caller.user.id))
    accounts.check_password(caller.user, body.password)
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
    factor.check_identity(app, db, caller.user, body.password, body.code)
    if not factor.is_on(db, caller.user.id):
        raise factor.wrong_code()
    codes = recovery.renew(db, caller.user.id)
    db.commit()
    return RecoveryCodes(codes=codes)


@router.post("/off", status_code=204)
def turn_off(body: Identity, caller: Caller, app: App, db: Db) -> None:
    """Turn the second factor off."""
    spend(app, db, LOGIN_PAIR, str(caller.user.id))
    factor.check_identity(app, db, caller.user, body.password, body.code)
    if factor.is_on(db, caller.user.id):
        factor.turn_off(app, db, caller.user.id, "factor_off")
        db.commit()
