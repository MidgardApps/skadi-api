"""Documents about passkeys. Bytes are base64url without padding, as in the browser."""

from datetime import datetime
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, Field

from skadi.fields import Body, Code, Line

_B64 = r"^[A-Za-z0-9_-]+$"
type Name = Annotated[str, Field(min_length=16, max_length=1366, pattern=_B64)]
type Raw = Annotated[str, Field(min_length=8, max_length=8192, pattern=_B64)]


class PasskeyProof(Body):
    """What a device signed. Its client data repeats the challenge of the options."""

    credential_id: Name
    client_data: Raw
    authenticator_data: Raw
    signature: Raw


class Proof(Body):
    """A code of the app or of the paper, or the answer of a passkey. The passkey goes first."""

    code: Code | None = None
    passkey: PasskeyProof | None = None


class NewPasskey(Body):
    """A passkey that a device just made, with the name that its owner gives it."""

    name: Line
    client_data: Raw
    attestation_object: Raw


class PasskeyOptions(BaseModel):
    """What a browser needs to ask a passkey for a signature. It counts once, for five minutes."""

    challenge: str
    # The name of the site, to which a passkey is tied.
    rp_id: str
    credential_ids: list[str]


class PasskeySetup(PasskeyOptions):
    """What a browser needs to make a passkey. The ones in `credential_ids` are there already."""

    # Not the id of the account: the passkey of the vault uses that one, and a device keeps only one
    # passkey for each user of a site.
    user_handle: str
    # Numbers of COSE, the best one first.
    algorithms: list[int]


class PasskeyView(BaseModel):
    """A passkey in the list of its owner."""

    id: UUID
    name: str
    created_at: datetime
    last_used_at: datetime | None
