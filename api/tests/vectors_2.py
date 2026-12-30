"""Fixed inputs of the vectors of protocol 2. Run `python tests/vectors_2.py` from api/ once.

It reuses the identifiers and the scalars of version 1. The older files never change.
`kem_v2.json` has the ML-KEM values. Python cannot choose the random bytes of an encapsulation, so
another library (@noble/post-quantum 0.8.1) made them, and a browser makes them again.
"""

import json
from pathlib import Path

from pydantic import BaseModel

import reference as ref
import vectors
import vectors_1_2

TARGET = Path(__file__).resolve().parents[2] / "protocol" / "vectors" / "v2.json"


class _Capsule(BaseModel):
    """The random bytes of one encapsulation, and its ciphertext."""

    random: str
    ciphertext: str


class _Lattice(BaseModel):
    """An ML-KEM key with what was sealed to it."""

    seed: str
    public_key: str
    messages: dict[str, _Capsule]


class _Made(BaseModel):
    """The file with the ML-KEM values."""

    admin: _Lattice
    team: _Lattice


MADE = _Made.model_validate_json(Path(__file__).with_name("kem_v2.json").read_bytes())
_NONCES = {
    "team_key": bytes(range(16, 28)),
    "envelope": bytes(range(48, 60)),
    "refund": bytes(range(80, 92)),
}
_EPHEMERAL = {"team_key": 0x5EED0021, "envelope": 0x5EED0022, "refund": 0x5EED0023}
KEY_CONTEXT = ref.context("skadi/team-key/2", vectors.TEAM, 2, vectors.ADMIN)


def admin() -> ref.Hybrid:
    """Return the keys of the example admin."""
    return ref.Hybrid(ref.private_key(0x5EED0001), ref.lattice_key(ref.unb64(MADE.admin.seed)))


def team() -> ref.Hybrid:
    """Return the keys of the example team."""
    return ref.Hybrid(vectors.team_key(), ref.lattice_key(ref.unb64(MADE.team.seed)))


def second(bound: bytes) -> bytes:
    """Return a context of protocol 1 with the number of protocol 2."""
    name, _, rest = bound.partition(b"\n")
    return name.removesuffix(b"/1") + b"/2\n" + rest


def private_keys() -> bytes:
    """Write the private keys of the team: the seed, and then the PKCS #8."""
    return ref.unb64(MADE.team.seed) + ref.pkcs8(vectors.team_key())


def seal(name: str, receiver: ref.Hybrid, plaintext: bytes, bound: bytes) -> ref.SealedTwice:
    """Seal one example."""
    made = MADE.admin if name == "team_key" else MADE.team
    kem = ref.unb64(made.messages[name].ciphertext)
    capsule = (receiver.lattice.decapsulate(kem), kem)
    own = ref.private_key(_EPHEMERAL[name])
    return ref.seal_twice(receiver.public(), plaintext, bound, own, _NONCES[name], capsule)


def examples() -> dict[str, tuple[ref.Hybrid, bytes, bytes]]:
    """Return the receiver, the plaintext, and the context of each example."""
    return {
        "team_key": (admin(), private_keys(), KEY_CONTEXT),
        "envelope": (team(), ref.padded(vectors.PROFILE), second(vectors.envelope_context())),
        "refund": (team(), ref.padded(vectors_1_2.FIELDS), second(vectors_1_2.refund_context())),
    }


def _document(name: str) -> dict[str, object]:
    """Write one example with everything that a reader needs to seal it again."""
    receiver, plaintext, bound = examples()[name]
    message = seal(name, receiver, plaintext, bound)
    made = MADE.admin if name == "team_key" else MADE.team
    return {
        "context": bound.decode(),
        "plaintext": ref.b64(plaintext),
        "ephemeral_private_key": ref.b64(ref.pkcs8(ref.private_key(_EPHEMERAL[name]))),
        "kem_random": made.messages[name].random,
        "sealed": {
            "version": 1,
            "ephemeral_key": ref.b64(message.ephemeral_key),
            "kem_ciphertext": ref.b64(message.kem_ciphertext),
            "iv": ref.b64(message.nonce),
            "ciphertext": ref.b64(message.ciphertext),
        },
    }


def _keys(kind: str, owner: str, keys: ref.Hybrid, seed: str) -> dict[str, object]:
    """Write a key pair of each kind, with the text that people compare."""
    point, lattice = keys.public()
    return {
        "private_key": ref.b64(ref.pkcs8(keys.curve)),
        "public_key": ref.b64(point),
        "kem_seed": seed,
        "kem_public_key": ref.b64(lattice),
        "fingerprint": ref.fingerprint_twice(kind, owner, (point, lattice)),
    }


def build() -> dict[str, dict[str, object]]:
    """Compute every vector."""
    return {
        "ids": {"team": vectors.TEAM, "admin": vectors.ADMIN, "team_key_version": 2},
        "admin": _keys("user", vectors.ADMIN, admin(), MADE.admin.seed),
        "team": _keys("team", vectors.TEAM, team(), MADE.team.seed),
        **{name: _document(name) for name in examples()},
    }


if __name__ == "__main__":
    TARGET.write_text(json.dumps(build(), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
