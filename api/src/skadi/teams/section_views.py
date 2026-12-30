"""Documents about the sections of a team."""

from typing import Literal
from uuid import UUID

from pydantic import BaseModel

from skadi.fields import Body, Line
from skadi.teams.queries import Role

type Kind = Literal["road", "trail", "other"]


class SectionBody(Body):
    """Name and kind of a section."""

    name: Line
    kind: Kind = "other"


class SectionView(BaseModel):
    """A section as a member of the team sees it."""

    id: UUID
    name: str
    # `road`, `trail`, or `other`. The list can grow.
    kind: str
    members: int
    # `admin`, `athlete`, or empty for somebody who is not in it.
    role: str | None


class SectionMemberView(BaseModel):
    """Somebody in a section, by alias."""

    user_id: UUID
    alias: str
    role: str


class SectionRole(Body):
    """What a member does in a section."""

    role: Role = "athlete"
