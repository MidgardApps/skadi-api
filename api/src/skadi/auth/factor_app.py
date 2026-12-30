"""The authenticator app of an account, and the codes that it shows."""

from uuid import UUID

from sqlalchemy.orm import Session

from skadi.auth.factor_keys import reveal
from skadi.auth.models import SecondFactor
from skadi.auth.one_time import matching_step
from skadi.deps import Context
from skadi.errors import ApiError


def wrong_code(status: int = 403) -> ApiError:
    """Build the reply for a code that does not fit, or that was used before."""
    return ApiError(status, "wrong_code", "O código não está certo. Espera pelo próximo e tenta.")


def has_app(db: Session, user_id: UUID) -> bool:
    """Tell whether an account has an authenticator app."""
    row = db.get(SecondFactor, user_id, populate_existing=True)
    return row is not None and row.confirmed_at is not None


def bare_code(code: str) -> str:
    """Drop what people add when they copy a code."""
    return "".join(code.split()).replace("-", "").upper()


def fits(app: Context, row: SecondFactor, code: str) -> bool:
    """Check a code of the app, and remember its step so that it works once (APP-AUTH-003)."""
    secret = reveal(app, row)
    step = matching_step(secret, code, app.now(), row.last_step) if secret else None
    if step is None:
        return False
    row.last_step = step
    return True
