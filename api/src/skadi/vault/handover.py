"""Hand the log of an athlete over from an old audit key to a new one (protocol 1.1, 7.8)."""

from uuid import UUID

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec, utils
from sqlalchemy import select
from sqlalchemy.orm import Session

from skadi.config import Settings
from skadi.deps import Context
from skadi.logging import log
from skadi.signing import b64, derive, point, sign, unb64
from skadi.vault.models import AuditEntry, AuditHandover

SIGNING_LABEL = "skadi/audit-key/1"
_CONTEXT = "skadi/audit-key-change/1"


def current_key(settings: Settings) -> ec.EllipticCurvePrivateKey:
    """Return the key that signs new entries."""
    return derive(settings.audit_secret, SIGNING_LABEL)


def hand_over(app: Context, db: Session, athlete_id: UUID) -> None:
    """Sign the new key with the old one, unless the log already follows the new key.

    The caller holds the lock of the athlete. Without `AUDIT_SECRET_PREVIOUS` there is no old key.
    """
    previous = app.settings.audit_secret_previous
    last = _last_entry(db, athlete_id)
    if not previous.get_secret_value() or last is None:
        return
    old, new = derive(previous, SIGNING_LABEL), b64(point(current_key(app.settings)))
    rows = handovers(db, athlete_id)
    trusted = rows[-1].public_key if rows else _signer(last, [new, b64(point(old))])
    if trusted == new:
        return
    if trusted != b64(point(old)):
        log("audit key has no handover")
        return
    sequence = last.sequence + 1
    message = f"{_CONTEXT}\n{sequence}\n{new}".encode()
    db.add(
        AuditHandover(
            athlete_id=athlete_id,
            position=len(rows) + 1,
            old_public_key=trusted,
            public_key=new,
            from_sequence=sequence,
            signature=b64(sign(old, message)),
        )
    )
    db.flush()


def handovers(db: Session, athlete_id: UUID) -> list[AuditHandover]:
    """Return the handovers of one log, oldest first."""
    query = select(AuditHandover).where(AuditHandover.athlete_id == athlete_id)
    return list(db.scalars(query.order_by(AuditHandover.position)))


def _last_entry(db: Session, athlete_id: UUID) -> AuditEntry | None:
    """Return the newest entry of one log."""
    query = select(AuditEntry).where(AuditEntry.athlete_id == athlete_id)
    entry: AuditEntry | None = db.scalar(query.order_by(AuditEntry.sequence.desc()).limit(1))
    return entry


def _signer(entry: AuditEntry, known: list[str]) -> str:
    """Return which of the known public keys signed an entry, or nothing."""
    raw = unb64(entry.signature)
    der = utils.encode_dss_signature(int.from_bytes(raw[:32]), int.from_bytes(raw[32:]))
    for public in known:
        key = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), unb64(public))
        try:
            key.verify(der, bytes.fromhex(entry.hash), ec.ECDSA(hashes.SHA256()))
        except InvalidSignature:
            continue
        return public
    return ""
