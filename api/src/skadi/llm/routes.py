"""Routes for app admins about the language model. The key never comes back."""

from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter
from pydantic import BaseModel, Field, SecretStr

from skadi.admin.access import AppAdmin, confirm, note
from skadi.auth.schemas import Identity
from skadi.deps import App, Db
from skadi.errors import NOTHING, ApiError
from skadi.jobs.queue import enqueue
from skadi.llm.choice import (
    SUGGESTED,
    USE,
    calls_on,
    current,
    deployed_key,
    is_readable,
    seal_key,
)
from skadi.llm.models import ModelChoice

router = APIRouter(prefix="/api/v1/admin/model", tags=["admin"])

type Provider = Literal["anthropic", "gemini", "openai"]

_FIRST_CALLS = 10


class ModelBody(Identity):
    """The model that reads the columns of lists. Without a key, the stored one stays."""

    provider: Provider
    model: Annotated[str, Field(max_length=100, pattern=r"^[A-Za-z0-9][A-Za-z0-9._:/-]*$")]
    daily_calls: Annotated[int, Field(ge=0, le=1000)]
    # What a header can carry.
    api_key: Annotated[SecretStr, Field(min_length=8, max_length=400)] | None = None


class ProviderView(BaseModel):
    """A provider, with models that are cheap and good enough."""

    code: str
    models: list[str]


class ModelView(BaseModel):
    """The choice, without its key."""

    # Empty without a model. Then only lists with known titles are read.
    provider: str | None
    model: str
    daily_calls: int
    calls_today: int
    # Empty for the key of the deployment.
    key_set_at: datetime | None
    # After a change of the secret of the server, the key has to be typed in again.
    key_unreadable: bool
    # none, waiting, works, or failed.
    test_state: str
    # How long the test took, or why it failed.
    test_note: str
    tested_at: datetime | None
    providers: list[ProviderView]


def _view(app: App, db: Db) -> ModelView:
    """Describe the choice."""
    calls = calls_on(db, app.now())
    providers = [ProviderView(code=code, models=names) for code, names in SUGGESTED.items()]
    row = current(app, db)
    if row is None:
        return ModelView(
            provider=None,
            model="",
            daily_calls=_FIRST_CALLS,
            calls_today=calls,
            key_set_at=None,
            key_unreadable=False,
            test_state="none",
            test_note="",
            tested_at=None,
            providers=providers,
        )
    return ModelView(
        provider=row.provider,
        model=row.model,
        daily_calls=row.daily_calls,
        calls_today=calls,
        key_set_at=row.key_set_at if row.sealed_key else None,
        key_unreadable=not is_readable(app, row),
        test_state=row.test_state,
        test_note=row.test_note,
        tested_at=row.tested_at,
        providers=providers,
    )


@router.get("")
def chosen_model(_caller: AppAdmin, app: App, db: Db) -> ModelView:
    """Return which model reads the columns of lists."""
    return _view(app, db)


@router.put("")
def choose_model(body: ModelBody, caller: AppAdmin, app: App, db: Db) -> ModelView:
    """Choose a model. The next question uses it."""
    confirm(app, db, caller, body)
    row = db.get(ModelChoice, USE, with_for_update=True)
    if row is None:
        row = ModelChoice(use=USE)
        db.add(row)
    if body.api_key is not None:
        row.sealed_key = seal_key(app, body.provider, body.api_key)
        row.key_set_at = app.now()
    elif row.provider != body.provider:
        # A key never goes to another provider.
        if deployed_key(app, body.provider) is None:
            raise ApiError(409, "key_needed", "Este fornecedor precisa de uma chave.")
        row.sealed_key, row.key_set_at = b"", app.now()
    row.provider, row.model, row.daily_calls = body.provider, body.model, body.daily_calls
    row.test_state, row.test_note, row.tested_at = "none", "", None
    note(app, db, caller.user.id, "model_chosen", None)
    db.commit()
    return _view(app, db)


@router.post("/forget", status_code=204)
def forget_model(body: Identity, caller: AppAdmin, app: App, db: Db) -> None:
    """Delete the choice with its key. Then the model of the deployment counts, if there is one."""
    confirm(app, db, caller, body)
    row = db.get(ModelChoice, USE)
    if row is not None:
        db.delete(row)
        note(app, db, caller.user.id, "model_forgotten", None)
    elif current(app, db) is not None:
        reason = "Este modelo vem da configuração do servidor, e só lá se desliga."
        raise ApiError(409, "model_of_server", reason)
    db.commit()


@router.post("/test", status_code=202, responses=NOTHING)
def test_model(_caller: AppAdmin, app: App, db: Db) -> None:
    """Let the worker ask one small question. It counts as a call of the day."""
    row = current(app, db, lock=True)
    if row is None:
        raise ApiError(409, "no_model", "Escolhe primeiro um modelo.")
    row.test_state, row.test_note = "waiting", ""
    db.merge(row)
    enqueue(db, app.now(), "model_test")
    db.commit()
