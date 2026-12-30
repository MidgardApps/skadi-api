"""Values that routes receive from the application."""

from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Annotated

from fastapi import Depends
from sqlalchemy.orm import Session

from skadi.catalog.client import Fetch, http_fetch
from skadi.config import Settings
from skadi.db import Sessions, make_engine, make_sessions
from skadi.lists.source import ListSource, http_lists
from skadi.llm.transport import AskModel, http_model, no_model
from skadi.mail import Sender, smtp_sender
from skadi.notices.push import Push, http_push


def utc_now() -> datetime:
    """Return the current time."""
    return datetime.now(UTC)


@dataclass(frozen=True)
class Context:
    """What the API and the worker share. Tests replace the clock."""

    settings: Settings
    sessions: Sessions
    send_mail: Sender
    fetch: Fetch
    push: Push
    now: Callable[[], datetime] = utc_now
    lists: ListSource = field(default_factory=ListSource)
    ask_model: AskModel = no_model


def make_context(settings: Settings) -> Context:
    """Connect a process to the database and the mail server."""
    sessions = make_sessions(make_engine(settings))
    return Context(
        settings,
        sessions,
        smtp_sender(settings),
        http_fetch(settings),
        http_push(),
        lists=http_lists(settings),
        ask_model=http_model(),
    )


def get_context() -> Context:
    """Stand for the context. `create_app` replaces this function with its own."""
    raise NotImplementedError


App = Annotated[Context, Depends(get_context)]


def get_db(app: App) -> Iterator[Session]:
    """Open a session for one request. Routes commit; an error rolls back."""
    with app.sessions() as session:
        yield session


Db = Annotated[Session, Depends(get_db)]
