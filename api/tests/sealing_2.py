"""Sealing with protocol 2, and the documents that hold it."""

import secrets

from cryptography.hazmat.primitives.asymmetric import mlkem

import reference as ref
from skadi.vault.documents import EnvelopeBody, Sealed
from skadi.vault.key_routes import KeyView
from vaults import moment, new_key


def new_pair() -> ref.Hybrid:
    """Create both key pairs."""
    return ref.Hybrid(new_key(), mlkem.MLKEM768PrivateKey.generate())


def seal(receiver: tuple[bytes, bytes], plaintext: bytes, bound: bytes) -> dict[str, str | int]:
    """Seal with fresh randomness and write the document."""
    message = ref.seal_twice(receiver, plaintext, bound, new_key(), secrets.token_bytes(12))
    return {
        "version": 1,
        "ephemeral_key": ref.b64(message.ephemeral_key),
        "kem_ciphertext": ref.b64(message.kem_ciphertext),
        "iv": ref.b64(message.nonce),
        "ciphertext": ref.b64(message.ciphertext),
    }


def read(document: Sealed) -> ref.SealedTwice:
    """Read a sealed message."""
    assert document.kem_ciphertext is not None
    parts = (document.ephemeral_key, document.iv, document.ciphertext, document.kem_ciphertext)
    return ref.SealedTwice(*(ref.unb64(part) for part in parts))


def public_of(view: KeyView) -> tuple[bytes, bytes]:
    """Return both public keys of a team."""
    assert view.public_key is not None
    assert view.kem_public_key is not None
    return ref.unb64(view.public_key), ref.unb64(view.kem_public_key)


def bound_of(document: dict[str, object]) -> bytes:
    """Build the authenticated values of an envelope."""
    names = ("team_id", "team_key_version", "race_id", "distance_id", "athlete_id", "id")
    fields = document["fields"]
    assert isinstance(fields, list)
    lines = [str(document[name]) for name in names]
    return ref.context("skadi/envelope/2", *lines, ",".join(fields), str(document["expires_at"]))


def read_envelope(key: ref.Hybrid, body: EnvelopeBody) -> bytes:
    """Decrypt like the browser of an admin."""
    document = {**body.model_dump(mode="json"), "expires_at": moment(body.expires_at)}
    return ref.unseal_twice(key, read(body.sealed), bound_of(document))
