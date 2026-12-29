"""Encrypt the keys of the authenticator apps, so a copy of the database alone gives no codes."""

import secrets
from uuid import UUID

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from pydantic import SecretStr

_LABEL = b"skadi/second-factor/1"
_NONCE = 12


def _cipher(secret: SecretStr) -> AESGCM:
    """Derive the key from a setting. The label keeps it apart from the signing keys."""
    seed = secret.get_secret_value().encode()
    return AESGCM(HKDF(hashes.SHA256(), 32, b"", _LABEL).derive(seed))


def seal(secret: SecretStr, owner: UUID, value: bytes) -> bytes:
    """Encrypt a value for one account."""
    nonce = secrets.token_bytes(_NONCE)
    return nonce + _cipher(secret).encrypt(nonce, value, owner.bytes)


def unseal(secret: SecretStr, owner: UUID, sealed: bytes) -> bytes | None:
    """Decrypt a value, or return nothing when the key or the account is another one."""
    try:
        return _cipher(secret).decrypt(sealed[:_NONCE], sealed[_NONCE:], owner.bytes)
    except InvalidTag:
        return None
