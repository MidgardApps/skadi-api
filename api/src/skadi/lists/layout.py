"""Ask sports-scraper which column holds what. Only masked columns go there."""

from collections.abc import Callable
from typing import Annotated

import httpx
from pydantic import BaseModel, Field, ValidationError

from skadi.config import Settings
from skadi.fields import Body
from skadi.lists.mask import MAX_COLUMNS, MaskedColumn
from skadi.lists.roles import ColumnRoles

# The model of the calendar has 20 seconds.
_TIMEOUT = 25.0


class LayoutQuestion(Body):
    """The masked columns of one list."""

    platform: Annotated[str, Field(pattern=r"^[a-z0-9_.-]{1,60}$")]
    columns: Annotated[list[MaskedColumn], Field(min_length=2, max_length=MAX_COLUMNS)]


class _Answer(BaseModel):
    """The part of the reply that matters."""

    columns: ColumnRoles


type AskLayout = Callable[[LayoutQuestion], ColumnRoles | None]


def http_layouts(settings: Settings) -> AskLayout:
    """Build the question to the configured calendar."""
    token = settings.scraper_api_token.get_secret_value()
    client = httpx.Client(
        base_url=f"{settings.scraper_api_base_url.rstrip('/')}/api/v1",
        timeout=httpx.Timeout(_TIMEOUT, connect=5),
        headers={"authorization": f"Bearer {token}"} if token else {},
    )

    def ask(question: LayoutQuestion) -> ColumnRoles | None:
        """Return the columns, or nothing when no model could tell."""
        try:
            reply = client.post("/results/layout", json=question.model_dump())
        except httpx.HTTPError:
            return None
        if reply.status_code != httpx.codes.OK:
            return None
        try:
            roles = _Answer.model_validate_json(reply.content).columns
        except ValidationError:
            return None
        return roles if _exist(roles, len(question.columns)) else None

    return ask


def _exist(roles: ColumnRoles, count: int) -> bool:
    """Tell whether every column of an answer exists."""
    given = roles.model_dump(exclude={"name", "two_part_time"}, exclude_none=True)
    return all(0 <= at < count for at in [*roles.name, *given.values()])
