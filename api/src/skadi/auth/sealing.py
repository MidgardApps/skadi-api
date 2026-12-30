"""Encrypt keys that the server has to use, so a copy of the database alone gives none of them."""

import secrets
from uuid import UUID

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from pydantic import SecretStr

# The label keeps the kinds of keys apart from each other, and from the signing keys.
SECOND_FACTOR = b"skadi/second-factor/1"
MODEL_KEY = b"skadi/model-key/1"
_NONCE = 12


def _cipher(secret: SecretStr, label: bytes) -> AESGCM:
    """Derive the key from a setting."""
    seed = secret.get_secret_value().encode()
    return AESGCM(HKDF(hashes.SHA256(), 32, b"", label).derive(seed))


def seal(secret: SecretStr, owner: UUID, value: bytes, label: bytes = SECOND_FACTOR) -> bytes:
    """Encrypt a value for one account, or for one provider."""
    nonce = secrets.token_bytes(_NONCE)
    return nonce + _cipher(secret, label).encrypt(nonce, value, owner.bytes)


def unseal(
    secret: SecretStr, owner: UUID, sealed: bytes, label: bytes = SECOND_FACTOR
) -> bytes | None:
    """Decrypt a value, or return nothing when the secret or the owner is another one."""
    try:
        return _cipher(secret, label).decrypt(sealed[:_NONCE], sealed[_NONCE:], owner.bytes)
    except InvalidTag:
        return None
