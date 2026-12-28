"""Fixed inputs of the vectors of protocol 1.2. Run `python tests/vectors_1_2.py` from api/ once.

It reuses the identifiers and the scalars of version 1. The older files never change.
The file leaves `ephemeral_key` out, because a reader computes it from the private key.
"""

import json
from pathlib import Path

import reference as ref
import vectors

TARGET = Path(__file__).resolve().parents[2] / "protocol" / "vectors" / "v1.2.json"
REFUND = "0b4d6c1e-7a52-4c3f-9a10-000000000007"
AMOUNT = 1850
# The example of the IBAN registry for Portugal, and the first bytes of a WebP file.
FIELDS = {
    "holder": "Inês D'Ávila Gonçalves",
    "iban": "PT50000201231234567890154",
    "receipt": "image/webp,UklGRg",
}
_NONCE = bytes(range(176, 188))


def refund_context(**changes: str | int) -> bytes:
    """Return the context of the example, with optional wrong values."""
    values: dict[str, str | int] = {
        "team": vectors.TEAM,
        "version": 2,
        "athlete": vectors.ATHLETE,
        "refund": REFUND,
        "amount": AMOUNT,
        "fields": ",".join(sorted(FIELDS)),
    }
    return ref.context("skadi/refund/1", *(values | changes).values())


def sealed_refund() -> ref.Sealed:
    """Seal the example to the example team."""
    public = ref.public_bytes(vectors.team_key())
    own = ref.private_key(0x5EED0005)
    return ref.seal(public, ref.padded(FIELDS), refund_context(), own, _NONCE)


def build() -> dict[str, dict[str, object]]:
    """Compute every vector."""
    message = sealed_refund()
    return {
        "refund": {
            "id": REFUND,
            "amount_cents": AMOUNT,
            "fields": sorted(FIELDS),
            "context": refund_context().decode(),
            "plaintext": ref.padded(FIELDS).decode(),
            "ephemeral_private_key": ref.b64(ref.pkcs8(ref.private_key(0x5EED0005))),
            "sealed": {
                "version": 1,
                "iv": ref.b64(message.nonce),
                "ciphertext": ref.b64(message.ciphertext),
            },
        }
    }


if __name__ == "__main__":
    TARGET.write_text(json.dumps(build(), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
