"""Routes of the passkeys of the signed-in account."""

from uuid import UUID

from fastapi import APIRouter

from skadi.auth import factor, factor_setup, passkeys
from skadi.auth.caller import Caller
from skadi.auth.passkey_schemas import NewPasskey, PasskeyOptions, PasskeySetup
from skadi.auth.schemas import Identity, RecoveryCodes
from skadi.auth.throttle import LOGIN_PAIR, spend
from skadi.deps import App, Db

router = APIRouter(prefix="/api/v1/auth/factor", tags=["auth"])


@router.post("/proof")
def ask_for_proof(caller: Caller, app: App, db: Db) -> PasskeyOptions:
    """Return what a browser needs to confirm something with a passkey."""
    found = passkeys.options(app, db, caller.user.id, "confirm")
    db.commit()
    return found


@router.post("/passkeys/setup")
def set_up_passkey(body: Identity, caller: Caller, app: App, db: Db) -> PasskeySetup:
    """Return what a device needs to make a passkey. An account with a factor proves itself."""
    spend(app, db, LOGIN_PAIR, str(caller.user.id))
    factor.check_identity(app, db, caller.user, body.password, body)
    found = passkeys.setup(app, db, caller.user.id)
    db.commit()
    return found


@router.post("/passkeys", status_code=201)
def add_passkey(body: NewPasskey, caller: Caller, app: App, db: Db) -> RecoveryCodes:
    """Store a passkey. The first method of an account gives the recovery codes."""
    codes = factor_setup.add_passkey(app, db, caller.user, caller.session, body)
    db.commit()
    return RecoveryCodes(codes=codes)


@router.post("/passkeys/{passkey_id}/remove", status_code=204)
def remove_passkey(passkey_id: UUID, body: Identity, caller: Caller, app: App, db: Db) -> None:
    """Take a passkey away. Without another method, the second factor is off."""
    spend(app, db, LOGIN_PAIR, str(caller.user.id))
    factor.check_identity(app, db, caller.user, body.password, body)
    factor_setup.remove_passkey(app, db, caller.user.id, passkey_id)
    db.commit()
