"""The model of an app admin or of the deployment, with its key and its limit of calls in a day."""

from datetime import UTC, datetime
from uuid import UUID

from pydantic import SecretStr
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from skadi.auth.sealing import MODEL_KEY, seal, unseal
from skadi.deps import Context
from skadi.llm.models import ModelChoice, ModelDay
from skadi.llm.transport import ModelError, Profile, Question
from skadi.logging import log

USE = "columns"
# Under this name the table keeps only the last test of the model of the deployment.
DEPLOYED = "deployed"
# Suggestions, cheapest first. Any other model of the provider can be typed in.
SUGGESTED: dict[str, list[str]] = {
    "gemini": ["gemini-3.1-flash-lite", "gemini-3.5-flash-lite"],
    "anthropic": ["claude-haiku-5-5"],
    "openai": [],
}
# A key is encrypted for its provider, so it opens for no other one.
_OWNERS = {
    "anthropic": UUID(int=1),
    "gemini": UUID(int=2),
    "openai": UUID(int=3),
}


def seal_key(app: Context, provider: str, key: SecretStr) -> bytes:
    """Encrypt the key of a provider."""
    value = key.get_secret_value().encode()
    return seal(app.settings.audit_secret, _OWNERS[provider], value, MODEL_KEY)


def deployed_key(app: Context, provider: str) -> SecretStr | None:
    """Return the key of the deployment, for its own provider only."""
    key = app.settings.llm_default_api_key
    same = provider == app.settings.llm_default_provider
    return key if same and key.get_secret_value() else None


def _deployed(app: Context, db: Session) -> ModelChoice | None:
    """Return the model that the environment names, with its last test. It is not in the session."""
    settings = app.settings
    provider = settings.llm_default_provider
    model = settings.llm_default_model or next(iter(SUGGESTED[provider]), "")
    if not model or deployed_key(app, provider) is None:
        return None
    row = ModelChoice(
        use=DEPLOYED,
        provider=provider,
        model=model,
        daily_calls=settings.llm_default_daily_budget,
        sealed_key=b"",
        key_set_at=app.now(),
        test_state="none",
        test_note="",
    )
    last = db.get(ModelChoice, DEPLOYED, populate_existing=True)
    if last is not None and (last.provider, last.model) == (provider, model):
        row.test_state, row.test_note, row.tested_at = (
            last.test_state,
            last.test_note,
            last.tested_at,
        )
    return row


def current(app: Context, db: Session, *, lock: bool = False) -> ModelChoice | None:
    """Return the choice of an app admin, or else the model of the deployment."""
    row = db.get(ModelChoice, USE, with_for_update=lock, populate_existing=True)
    return row or _deployed(app, db)


def _reveal(app: Context, row: ModelChoice) -> SecretStr | None:
    """Decrypt a key. One of before a change of `AUDIT_SECRET` gets the new secret."""
    if not row.sealed_key:
        return deployed_key(app, row.provider)
    owner = _OWNERS[row.provider]
    key = unseal(app.settings.audit_secret, owner, row.sealed_key, MODEL_KEY)
    previous = app.settings.audit_secret_previous
    if key is None and previous.get_secret_value():
        key = unseal(previous, owner, row.sealed_key, MODEL_KEY)
        if key is not None:
            row.sealed_key = seal(app.settings.audit_secret, owner, key, MODEL_KEY)
    if key is None:
        log("model_key_unreadable", code="audit_secret")
        return None
    return SecretStr(key.decode())


def is_readable(app: Context, row: ModelChoice) -> bool:
    """Tell whether this server can use the stored key."""
    return _reveal(app, row) is not None


def change_key(app: Context, db: Session) -> None:
    """Encrypt the key with a new `AUDIT_SECRET`, so the old one is needed only for a day."""
    row = db.get(ModelChoice, USE, with_for_update=True)
    if row is not None:
        _reveal(app, row)
    db.commit()


def calls_on(db: Session, now: datetime) -> int:
    """Count the questions of a day (UTC)."""
    row = db.get(ModelDay, now.astimezone(UTC).date(), populate_existing=True)
    return row.calls if row else 0


def _take_call(app: Context, most: int) -> bool:
    """Take one call from the budget of the day. It counts also when the answer is lost."""
    fresh = insert(ModelDay).values(day=app.now().astimezone(UTC).date(), calls=1)
    taken = fresh.on_conflict_do_update(
        index_elements=[ModelDay.day],
        set_={"calls": ModelDay.calls + 1},
        where=ModelDay.calls < most,
    ).returning(ModelDay.calls)
    with app.sessions() as db:
        calls = db.scalar(taken) if most > 0 else None
        db.commit()
    return calls is not None


def ask(app: Context, question: Question) -> str:
    """Ask the current model within its budget. No connection stays open while it thinks."""
    with app.sessions() as db:
        row = current(app, db)
        if row is None:
            raise ModelError("off")
        key, most = _reveal(app, row), row.daily_calls
        profile = Profile(row.provider, row.model, key or SecretStr(""))
        db.commit()
    if key is None:
        raise ModelError("key")
    if not _take_call(app, most):
        raise ModelError("budget")
    return app.ask_model(question, profile)
