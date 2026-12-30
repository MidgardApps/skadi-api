"""Tables of the language model: the choice, the calls of a day, and what it said."""

from datetime import date, datetime

from sqlalchemy import CheckConstraint
from sqlalchemy.orm import Mapped, mapped_column

from skadi.models import Base


class ModelChoice(Base):
    """The model that an app admin chose. Without a row, the one of the deployment counts."""

    __tablename__ = "model_choices"
    __table_args__ = (
        CheckConstraint("provider in ('anthropic', 'gemini', 'openai')", name="provider"),
        CheckConstraint("test_state in ('none', 'waiting', 'works', 'failed')", name="test_state"),
    )

    # `columns`, or `deployed` for the last test of the model of the deployment.
    use: Mapped[str] = mapped_column(primary_key=True)
    provider: Mapped[str]
    model: Mapped[str]
    daily_calls: Mapped[int]
    # Encrypted with a key that is derived from `AUDIT_SECRET`, for this provider only. Empty when
    # the key of the deployment is used.
    sealed_key: Mapped[bytes]
    key_set_at: Mapped[datetime]
    tested_at: Mapped[datetime | None]
    test_state: Mapped[str]
    test_note: Mapped[str]


class ModelDay(Base):
    """How many questions went out on a day (UTC)."""

    __tablename__ = "model_days"

    day: Mapped[date] = mapped_column(primary_key=True)
    calls: Mapped[int]


class ListLayout(Base):
    """What the columns of one kind of list hold. Its question has no value of anybody."""

    __tablename__ = "list_layouts"
    __table_args__ = (
        CheckConstraint("state in ('waiting', 'known', 'failed')", name="state"),
        CheckConstraint("(state = 'known') = (roles is not null)", name="roles"),
    )

    digest: Mapped[bytes] = mapped_column(primary_key=True)
    # The masked columns as JSON, for the worker.
    question: Mapped[str]
    roles: Mapped[str | None]
    state: Mapped[str]
    asked_at: Mapped[datetime]
