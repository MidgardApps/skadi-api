"""Fixed inputs of the vectors of protocol 2.1. Run `python tests/vectors_2_1.py` from api/ once.

It has the key of a section and an envelope that is sealed to it. The older files never change.
`kem_v2_1.json` has the ML-KEM values, made like the ones of `kem_v2.json`.
The file leaves `ephemeral_key` out, because a reader computes it from the private key.
"""

import json
from pathlib import Path

from pydantic import BaseModel

import reference as ref
import vectors
import vectors_2
from kem_values import Lattice

TARGET = Path(__file__).resolve().parents[2] / "protocol" / "vectors" / "v2.1.json"
SECTION = "0b4d6c1e-7a52-4c3f-9a10-000000000008"
OTHER = "0b4d6c1e-7a52-4c3f-9a10-000000000009"
VERSION = 3


class _Made(BaseModel):
    """The file with the ML-KEM values."""

    admin: Lattice
    section: Lattice


MADE = _Made.model_validate_json(Path(__file__).with_name("kem_v2_1.json").read_bytes())
_NONCES = {"section_key": bytes(range(112, 124)), "envelope": bytes(range(144, 156))}
_EPHEMERAL = {"section_key": 0x5EED0031, "envelope": 0x5EED0032}


def section() -> ref.Hybrid:
    """Return the keys of the example section."""
    return ref.Hybrid(ref.private_key(0x5EED0004), ref.lattice_key(ref.unb64(MADE.section.seed)))


def key_context(owner: str = SECTION) -> bytes:
    """Return the context of the copy of the key for the admin."""
    return ref.context("skadi/section-key/1", vectors.TEAM, owner, VERSION, vectors.ADMIN)


def envelope_context(owner: str = SECTION) -> bytes:
    """Return the context of the envelope."""
    fields = "birth_date,full_name,shirt_size"
    place = (vectors.RACE, vectors.DISTANCE, vectors.ATHLETE, vectors.ENVELOPE)
    head = ("skadi/section-envelope/1", vectors.TEAM, owner, VERSION)
    return ref.context(*head, *place, fields, vectors.EXPIRES)


def _made(name: str) -> Lattice:
    """Return the KEM values of the receiver of a message."""
    return MADE.admin if name == "section_key" else MADE.section


def examples() -> dict[str, tuple[ref.Hybrid, bytes, bytes]]:
    """Return the receiver, the plaintext, and the context of each example."""
    keys = section()
    private = ref.unb64(MADE.section.seed) + ref.pkcs8(keys.curve)
    return {
        "section_key": (vectors_2.admin(), private, key_context()),
        "envelope": (keys, ref.padded(vectors.PROFILE), envelope_context()),
    }


def seal(name: str) -> ref.SealedTwice:
    """Seal one example."""
    receiver, plaintext, bound = examples()[name]
    kem = ref.unb64(_made(name).messages[name].ciphertext)
    capsule = (receiver.lattice.decapsulate(kem), kem)
    own = ref.private_key(_EPHEMERAL[name])
    return ref.seal_twice(receiver.public(), plaintext, bound, own, _NONCES[name], capsule)


def _refused(name: str) -> dict[str, str]:
    """List contexts with which a message does not open."""
    if name == "section_key":
        team = ref.context("skadi/team-key/2", vectors.TEAM, VERSION, vectors.ADMIN)
        return {"other_section": key_context(OTHER).decode(), "key_of_the_team": team.decode()}
    lines = envelope_context().decode().split("\n")
    return {
        "other_section": envelope_context(OTHER).decode(),
        "envelope_of_the_team": "\n".join(["skadi/envelope/2", lines[1], *lines[3:]]),
    }


def _document(name: str) -> dict[str, object]:
    """Write one example with everything that a reader needs to seal it again."""
    _, plaintext, bound = examples()[name]
    message = seal(name)
    return {
        "context": bound.decode(),
        "refused_contexts": _refused(name),
        "plaintext": ref.b64(plaintext),
        "ephemeral_private_key": ref.b64(ref.pkcs8(ref.private_key(_EPHEMERAL[name]))),
        "kem_random": _made(name).messages[name].random,
        "sealed": {
            "version": 1,
            "kem_ciphertext": ref.b64(message.kem_ciphertext),
            "iv": ref.b64(message.nonce),
            "ciphertext": ref.b64(message.ciphertext),
        },
    }


def build() -> dict[str, dict[str, object]]:
    """Compute every vector. The keys of the admin are the ones of `v2.json`."""
    point, lattice = section().public()
    return {
        "ids": {
            "team": vectors.TEAM,
            "section": SECTION,
            "admin": vectors.ADMIN,
            "section_key_version": VERSION,
        },
        "section": {
            "private_key": ref.b64(ref.pkcs8(section().curve)),
            "public_key": ref.b64(point),
            "kem_seed": MADE.section.seed,
            "kem_public_key": ref.b64(lattice),
            "fingerprint": ref.fingerprint_twice("section", SECTION, (point, lattice)),
        },
        **{name: _document(name) for name in examples()},
    }


if __name__ == "__main__":
    TARGET.write_text(json.dumps(build(), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
