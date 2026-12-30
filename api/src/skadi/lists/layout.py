"""The question which column of a list holds what. Only masked columns are in it."""

from collections.abc import Callable
from typing import Annotated

from pydantic import Field

from skadi.fields import Body
from skadi.lists.mask import MAX_COLUMNS, MaskedColumn
from skadi.lists.roles import ColumnRoles


class LayoutQuestion(Body):
    """The masked columns of one list."""

    platform: Annotated[str, Field(pattern=r"^[a-z0-9_.-]{1,60}$")]
    columns: Annotated[list[MaskedColumn], Field(min_length=2, max_length=MAX_COLUMNS)]


type AskLayout = Callable[[LayoutQuestion], ColumnRoles | None]


def exist(roles: ColumnRoles, count: int) -> bool:
    """Tell whether every column of an answer exists."""
    given = roles.model_dump(exclude={"name", "two_part_time"}, exclude_none=True)
    return all(0 <= at < count for at in [*roles.name, *given.values()])
