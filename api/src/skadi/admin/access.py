"""Who may open the pages for the whole app."""

from typing import Annotated
from uuid import UUID

from fastapi import Depends
from sqlalchemy.orm import Session

from skadi.admin.models import AdminAction
from skadi.auth import factor
from skadi.auth.caller import Caller, CallerInfo
from skadi.auth.schemas import Identity
from skadi.auth.throttle import LOGIN_PAIR, spend
from skadi.deps import Context
from skadi.errors import ApiError, not_found


def get_app_admin(caller: Caller) -> CallerInfo:
    """Let an app admin in, always with a second factor. For everybody else there is no page."""
    if not caller.user.app_admin:
        raise not_found()
    if caller.session.factor_at is None:
        title = "Liga primeiro o segundo fator na tua conta, e entra outra vez."
        raise ApiError(403, "second_factor_needed", title)
    return caller


AppAdmin = Annotated[CallerInfo, Depends(get_app_admin)]


def confirm(app: Context, db: Session, caller: CallerInfo, proof: Identity) -> None:
    """Ask for the password and a code again, so an open browser alone changes nothing."""
    spend(app, db, LOGIN_PAIR, str(caller.user.id))
    factor.check_identity(app, db, caller.user, proof.password, proof.code)


def note(app: Context, db: Session, admin: UUID | None, action: str, user: UUID | None) -> None:
    """Write down what was done. Without an admin, a command on the server did it."""
    db.add(AdminAction(admin_id=admin, user_id=user, action=action, at=app.now()))
