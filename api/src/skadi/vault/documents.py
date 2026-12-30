"""Documents of `protocol/schemas`. The server checks their shape and cannot read them."""

from typing import Annotated, Literal
from uuid import UUID

from pydantic import AwareDatetime, Field

from skadi.errors import ApiError
from skadi.fields import Body

B64 = r"^[A-Za-z0-9_-]+$"

_FINAL = (
    "Closed for v1: the list is final until the next major version, and a client may rely on it."
)

type FieldName = Annotated[
    Literal[
        "birth_date",
        "emergency_contact",
        "full_name",
        "gender",
        "id_document",
        "license_expiry",
        "license_number",
        "meal_preference",
        "medical_expiry",
        "nationality",
        "phone",
        "shirt_size",
        "tax_number",
    ],
    Field(description=_FINAL),
]

PublicKey = Annotated[str, Field(min_length=87, max_length=87, pattern=B64)]
# ML-KEM-768 (FIPS 203): 1184 bytes for the key, and 1088 for the ciphertext.
KemPublicKey = Annotated[str, Field(min_length=1579, max_length=1579, pattern=B64)]
KemCiphertext = Annotated[str, Field(min_length=1451, max_length=1451, pattern=B64)]
Digest = Annotated[str, Field(min_length=43, max_length=43, pattern=B64)]
Iv = Annotated[str, Field(min_length=16, max_length=16, pattern=B64)]
FieldNames = Annotated[list[FieldName], Field(min_length=1, max_length=13)]


def old_protocol() -> ApiError:
    """Build the reply for a document that is sealed in a way that its key does not take."""
    title = "Esta página é antiga. Atualiza-a e tenta outra vez."
    return ApiError(409, "old_protocol", title)


class Sealed(Body):
    """A message sealed to a public key. With a KEM ciphertext it is one of protocol 2.

    `version` is the form of the document in API v1, so it does not change with the protocol.
    """

    version: Literal[1]
    ephemeral_key: PublicKey
    kem_ciphertext: KemCiphertext | None = None
    iv: Iv
    ciphertext: Annotated[str, Field(max_length=24_000, pattern=B64)]

    def fits(self, kem_public_key: str | None) -> bool:
        """Tell whether the message has the protocol that the key of the receiver asks for."""
        return (self.kem_ciphertext is None) == (kem_public_key is None)


class EnvelopeBody(Body):
    """An envelope. Everything except `sealed` is authenticated by the encryption."""

    id: UUID
    team_id: UUID
    # Whose key it is sealed to. Without it, the key of the team.
    section_id: UUID | None = None
    # The version of that key.
    team_key_version: Annotated[int, Field(ge=1)]
    race_id: UUID
    distance_id: UUID
    athlete_id: UUID
    fields: FieldNames
    expires_at: AwareDatetime
    sealed: Sealed


class Derivation(Body):
    """How the passphrase becomes a key. Weak parameters are refused."""

    name: Literal["argon2id"]
    memory_kib: Annotated[int, Field(ge=65_536, le=1_048_576)]
    passes: Annotated[int, Field(ge=3, le=10)]
    lanes: Literal[1]
    salt: Annotated[str, Field(min_length=22, max_length=22, pattern=B64)]


class Wrap(Body):
    """The vault key, encrypted with one way to unlock it."""

    method: Annotated[Literal["passphrase", "passkey"], Field(description=_FINAL)]
    credential_id: Annotated[str, Field(max_length=1400, pattern=B64)] | None = None
    iv: Iv
    ciphertext: Annotated[str, Field(min_length=64, max_length=64, pattern=B64)]


class VaultBackup(Body):
    """An encrypted vault."""

    format: Literal["skadi/vault"]
    version: Literal[1]
    user_id: UUID
    revision: Annotated[int, Field(ge=1)]
    kdf: Derivation
    wraps: Annotated[list[Wrap], Field(min_length=1, max_length=8)]
    iv: Iv
    ciphertext: Annotated[str, Field(max_length=2_800_000, pattern=B64)]
