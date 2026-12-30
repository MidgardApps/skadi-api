"""A security key in software, for the tests of passkeys."""

import hashlib
import json
import secrets
from dataclasses import dataclass, field

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from fido2 import cbor

import reference as ref
from skadi.auth.passkey_schemas import PasskeyOptions, PasskeySetup

ORIGIN = "https://testserver"
SITE = "testserver"
_PRESENT, _WITH_KEY = 0x01, 0x40


@dataclass
class Authenticator:
    """One key. The fields say what a wrong page or a copied key would do."""

    origin: str = ORIGIN
    site: str = SITE
    counter: int = 0
    step: int = 1
    flags: int = _PRESENT
    inside: bool = False
    name: bytes = field(default_factory=lambda: secrets.token_bytes(32))
    key: ec.EllipticCurvePrivateKey = field(
        default_factory=lambda: ec.generate_private_key(ec.SECP256R1())
    )

    def _client_data(self, kind: str, challenge: str) -> bytes:
        """Write what the browser adds."""
        found = {"type": kind, "challenge": challenge, "origin": self.origin}
        return json.dumps({**found, "crossOrigin": self.inside}).encode()

    def _head(self, flags: int) -> bytes:
        """Write the site, the flags, and the counter."""
        self.counter += self.step
        site = hashlib.sha256(self.site.encode()).digest()
        return site + bytes([flags]) + self.counter.to_bytes(4)

    def _public(self) -> dict[int, int | bytes]:
        """Return the public key in the form of COSE."""
        point = ref.public_bytes(self.key)
        # Elliptic curve, ES256, P-256, and the two halves of the point (RFC 9053).
        return {1: 2, 3: -7, -1: 1, -2: point[1:33], -3: point[33:]}

    def make(self, options: PasskeySetup, name: str = "Telemóvel") -> dict[str, str]:
        """Answer a setup."""
        size = len(self.name).to_bytes(2)
        about = bytes(16) + size + self.name + cbor.encode(self._public())
        data = self._head(self.flags | _WITH_KEY) + about
        document = cbor.encode({"fmt": "none", "attStmt": {}, "authData": data})
        return {
            "name": name,
            "client_data": ref.b64(self._client_data("webauthn.create", options.challenge)),
            "attestation_object": ref.b64(document),
        }

    def sign(self, options: PasskeyOptions, kind: str = "webauthn.get") -> dict[str, str]:
        """Answer a question."""
        client = self._client_data(kind, options.challenge)
        data = self._head(self.flags)
        signed = data + hashlib.sha256(client).digest()
        return {
            "credential_id": ref.b64(self.name),
            "client_data": ref.b64(client),
            "authenticator_data": ref.b64(data),
            "signature": ref.b64(self.key.sign(signed, ec.ECDSA(hashes.SHA256()))),
        }
