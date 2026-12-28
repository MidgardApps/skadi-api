"""What a client does with the handovers of the audit log."""

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec, utils

import reference as ref
from skadi.vault.audit_routes import AuditPage


def signed_by(public: str, page: AuditPage, at: int) -> bool:
    """Tell whether a key signed an entry."""
    raw = ref.unb64(page.items[at].signature)
    der = utils.encode_dss_signature(int.from_bytes(raw[:32]), int.from_bytes(raw[32:]))
    key = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), ref.unb64(public))
    try:
        key.verify(der, bytes.fromhex(page.items[at].hash), ec.ECDSA(hashes.SHA256()))
    except InvalidSignature:
        return False
    return True


def follow(page: AuditPage, trusted: str) -> str:
    """Accept every handover like a client, and return the key that it ends with."""
    for change in page.handovers:
        assert change.old_public_key == trusted
        new, proof = ref.unb64(change.public_key), ref.unb64(change.signature)
        assert ref.endorsed(ref.unb64(trusted), change.from_sequence, new, proof)
        trusted = change.public_key
    return trusted
