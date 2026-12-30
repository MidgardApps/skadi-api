"""Check what a passkey signed. The library reads the formats and the signatures."""

import hashlib
from dataclasses import dataclass
from urllib.parse import urlsplit
from uuid import UUID

from fido2.server import Fido2Server, reject_cross_origin
from fido2.utils import websafe_decode, websafe_encode
from fido2.webauthn import (
    AttestedCredentialData,
    AuthenticatorData,
    CollectedClientData,
    PublicKeyCredentialRpEntity,
)

from skadi.auth.passkey_schemas import NewPasskey, PasskeyProof
from skadi.config import Settings
from skadi.logging import log

# ES256 for phones and security keys, EdDSA, and RS256 for older Windows computers.
ALGORITHMS = (-7, -8, -257)
_NO_MODEL = bytes(16)


@dataclass(frozen=True)
class Signed:
    """A key that signed the challenge, and how often it signed so far."""

    credential_id: bytes
    # The id and the public key, as the library writes them, without the model of the device.
    credential: bytes
    counter: int


def rp_id(settings: Settings) -> str:
    """Return the name of the site, which is the host of the public address."""
    return urlsplit(settings.public_url).hostname or ""


def user_handle(user_id: UUID) -> str:
    """Return the name of an account for its passkeys. It says nothing about the account."""
    return websafe_encode(hashlib.sha256(f"skadi/factor-handle/1\n{user_id}".encode()).digest())


def _server(settings: Settings) -> Fido2Server:
    """Accept only pages of the public address, and no page inside another one."""
    address = urlsplit(settings.public_url)
    origin = f"{address.scheme}://{address.netloc}"
    return Fido2Server(
        PublicKeyCredentialRpEntity(name="Skadi", id=rp_id(settings)),
        verify_origin=lambda found: found == origin,
        allowed_algorithms=ALGORITHMS,
        verify_top_origin=reject_cross_origin,
    )


def challenge_in(client_data: str) -> str:
    """Return the challenge that somebody answers, or nothing for data that is none."""
    try:
        return websafe_encode(CollectedClientData(websafe_decode(client_data)).challenge)
    except (ValueError, KeyError, TypeError, AttributeError):
        return ""


def raw(text: str) -> bytes:
    """Decode the name of a passkey, or return nothing for a text that is none."""
    try:
        return websafe_decode(text)
    except ValueError:
        return b""


def read_new(settings: Settings, challenge: str, made: NewPasskey) -> Signed | None:
    """Check a new passkey. What the device says about its maker is not looked at."""
    state = {"challenge": challenge, "user_verification": None, "allowed_algorithms": ALGORITHMS}
    # The library reads the id out of the signed part, and repeats it here only for the form.
    document = {
        "rawId": "",
        "response": {
            "clientDataJSON": made.client_data,
            "attestationObject": made.attestation_object,
        },
    }
    try:
        data = _server(settings).register_complete(state, document)
    except Exception as error:
        # The input is from outside, and the parsers raise many kinds. Each one is a refusal.
        log("passkey_refused", code=type(error).__name__)
        return None
    found = data.credential_data
    if found is None:
        return None
    stored = AttestedCredentialData.create(_NO_MODEL, found.credential_id, found.public_key)
    return Signed(found.credential_id, bytes(stored), data.counter)


def read_proof(
    settings: Settings, challenge: str, credential: bytes, proof: PasskeyProof
) -> int | None:
    """Return the counter of a passkey that signed the challenge, or nothing."""
    state = {"challenge": challenge, "user_verification": None}
    document = {
        "rawId": proof.credential_id,
        "response": {
            "clientDataJSON": proof.client_data,
            "authenticatorData": proof.authenticator_data,
            "signature": proof.signature,
        },
    }
    try:
        known = [AttestedCredentialData(credential)]
        _server(settings).authenticate_complete(state, known, document)
        return AuthenticatorData(websafe_decode(proof.authenticator_data)).counter
    except Exception as error:
        # As above.
        log("passkey_refused", code=type(error).__name__)
        return None
