"""Find which column of a list of results holds what. Only titles and masked values are used.

The answer is stored, so the next list with the same columns needs no model.
"""

from datetime import timedelta

from pydantic import ValidationError
from sqlalchemy import delete
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from skadi.deps import Context
from skadi.jobs.queue import enqueue
from skadi.lists.layout import LayoutQuestion
from skadi.lists.roles import ColumnRoles
from skadi.llm.choice import ask
from skadi.llm.columns import digest_of, fits, question_about
from skadi.llm.models import ListLayout
from skadi.llm.transport import ModelError
from skadi.llm.wire import read_answer
from skadi.logging import log

# What no model could say is asked again after this time.
_RETRY = timedelta(hours=1)


def _keep(app: Context, digest: bytes, body: LayoutQuestion, roles: ColumnRoles | None) -> None:
    """Store an answer, or that there is none."""
    values = {
        "state": "known" if roles else "failed",
        "roles": roles.model_dump_json(exclude_none=True) if roles else None,
        "asked_at": app.now(),
    }
    fresh = insert(ListLayout).values(digest=digest, question=body.model_dump_json(), **values)
    with app.sessions() as db:
        db.execute(fresh.on_conflict_do_update(index_elements=[ListLayout.digest], set_=values))
        db.commit()


def _known(row: ListLayout | None) -> ColumnRoles | None:
    """Read a stored answer."""
    return ColumnRoles.model_validate_json(row.roles) if row and row.roles else None


def answer(app: Context, body: LayoutQuestion) -> ColumnRoles | None:
    """Say what the columns hold, from an earlier answer or from the model. For the worker."""
    digest = digest_of(body)
    with app.sessions() as db:
        known = _known(db.get(ListLayout, digest))
    if known is not None:
        return known
    roles = _asked(app, body)
    _keep(app, digest, body, roles)
    return roles


def _asked(app: Context, body: LayoutQuestion) -> ColumnRoles | None:
    """Ask the model, and refuse an answer that the shapes contradict."""
    try:
        roles = read_answer(ask(app, question_about(body)), ColumnRoles)
    except (ModelError, ValidationError) as error:
        reason = str(error) if isinstance(error, ModelError) else "unreadable"
        log("model_failed", code=reason)
        return None
    if not fits(roles, body.columns):
        log("model_failed", code="does_not_fit")
        return None
    return roles


def look_up(app: Context, db: Session, body: LayoutQuestion) -> tuple[str, ColumnRoles | None]:
    """Return a stored answer, or let the worker ask. The API has no way to the internet."""
    digest = digest_of(body)
    fresh = insert(ListLayout).values(
        digest=digest, question=body.model_dump_json(), state="waiting", asked_at=app.now()
    )
    new = db.scalar(
        fresh.on_conflict_do_nothing(index_elements=[ListLayout.digest]).returning(
            ListLayout.digest
        )
    )
    if new is not None:
        enqueue(db, app.now(), "layout", {"digest": digest.hex()})
    row = db.get_one(ListLayout, digest, populate_existing=True)
    return row.state, _known(row)


def answer_waiting(app: Context, db: Session, payload: dict[str, str]) -> None:
    """Ask about the list of a person who waits in front of the page."""
    row = db.get(ListLayout, bytes.fromhex(payload["digest"]))
    if row is None or row.state != "waiting":
        return
    body = LayoutQuestion.model_validate_json(row.question)
    db.commit()
    answer(app, body)


def prune(app: Context, db: Session) -> None:
    """Forget what no model could say after an hour, so the next list asks again."""
    old = app.now() - _RETRY
    db.execute(delete(ListLayout).where(ListLayout.state != "known", ListLayout.asked_at < old))
