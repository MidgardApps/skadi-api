"""The sealed document of a refund (protocol, section 8). The server cannot read it."""

from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field

from skadi.fields import Body
from skadi.vault.documents import B64, Sealed

# 2 MiB of plaintext and the tag, as base64url.
_LONGEST = 2_796_224

Amount = Annotated[int, Field(ge=1, le=10_000_000)]


class SealedFile(Sealed):
    """A sealed message with room for a file."""

    ciphertext: Annotated[str, Field(max_length=_LONGEST, pattern=B64)]


class DocumentBody(Body):
    """The sealed document. The encryption authenticates the names of the fields."""

    team_key_version: Annotated[int, Field(ge=1)]
    fields: Annotated[list[Literal["holder", "iban", "receipt"]], Field(min_length=2, max_length=3)]
    sealed: SealedFile


class RefundBody(Body):
    """A new request. The device creates the id, because the encryption authenticates it."""

    id: UUID
    team_id: UUID
    race_id: UUID
    athlete_id: UUID
    amount_cents: Amount
    document: DocumentBody
