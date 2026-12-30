"""Documents about the key of a team or of a section."""

from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, Field

from skadi.fields import Body
from skadi.vault.documents import Sealed


class WrapBody(Body):
    """The private key, sealed to one admin."""

    user_id: UUID
    sealed: Sealed


Wraps = Annotated[list[WrapBody], Field(min_length=1, max_length=50)]


class Holder(BaseModel):
    """Somebody who can get the key, and with it open the data."""

    user_id: UUID
    alias: str


class AdminKey(Holder):
    """An admin, and whether they can open envelopes."""

    public_key: str | None
    # Empty until the admin opens the vault with a client of protocol 2.
    kem_public_key: str | None
    has_key: bool


class KeyView(BaseModel):
    """The key of a team or of a section as one member sees it."""

    # Zero before the first key.
    version: int
    public_key: str | None
    kem_public_key: str | None
    # False after an admin left, until another admin creates a new version.
    usable: bool
    own_wrap: Sealed | None
    # Everybody who can open what is sealed to this key, or can get a copy of it.
    holders: list[Holder]
    # Only for these admins themselves.
    admins: list[AdminKey]
