"""The neutral label of an account whose owner chose no alias."""

import secrets

from sqlalchemy import select
from sqlalchemy.orm import Session

from skadi.auth.models import User

_FIRST = 10_000
_NUMBERS = 90_000


def _new_label(db: Session) -> str:
    """Return a free label. It is random, so it says nothing about the address or the id."""
    tries, label = 0, ""
    while not label or db.scalar(select(User.id).where(User.alias == label).limit(1)) is not None:
        tries += 1
        # The numbers get longer when most of the short ones are taken.
        label = f"Atleta {_FIRST + secrets.randbelow(_NUMBERS * tries)}"
    return label


def set_alias(db: Session, user: User, alias: str | None) -> None:
    """Give an account the alias that its owner chose, or a label. A label does not change."""
    if alias is not None:
        user.alias, user.alias_chosen = alias, True
    elif user.alias_chosen is not False:
        user.alias, user.alias_chosen = _new_label(db), False
