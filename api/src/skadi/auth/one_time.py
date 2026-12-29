"""Codes of an authenticator app (RFC 6238): six digits that change every 30 seconds."""

import base64
import hmac
import secrets
from datetime import datetime
from urllib.parse import quote, urlencode

_ISSUER = "Skadi"
_DIGITS = 6
_CODES = 1_000_000
_SECONDS = 30
# The clock of a phone may be one step early or late.
_LEEWAY = 1


def new_secret() -> bytes:
    """Return 160 random bits, the size that RFC 4226 recommends."""
    return secrets.token_bytes(20)


def as_text(secret: bytes) -> str:
    """Return the secret as people type it into an app."""
    return base64.b32encode(secret).decode()


def setup_address(secret: bytes, email: str) -> str:
    """Return the address that an app reads from the picture."""
    label = quote(f"{_ISSUER}:{email}", safe=":")
    return f"otpauth://totp/{label}?{urlencode({'secret': as_text(secret), 'issuer': _ISSUER})}"


def step_of(now: datetime) -> int:
    """Return the number of the time step."""
    return int(now.timestamp()) // _SECONDS


def code_of(secret: bytes, step: int) -> str:
    """Return the code of one step. Every app expects HMAC-SHA-1, which is still sound here."""
    mac = hmac.digest(secret, step.to_bytes(8), "sha1")
    start = mac[-1] & 0x0F
    number = int.from_bytes(mac[start : start + 4]) & 0x7FFFFFFF
    return str(number % _CODES).zfill(_DIGITS)


def matching_step(secret: bytes, code: str, now: datetime, last: int) -> int | None:
    """Return the step that a code belongs to. A step up to `last` was used and never fits again."""
    current = step_of(now)
    for step in range(max(current - _LEEWAY, last + 1), current + _LEEWAY + 1):
        if hmac.compare_digest(code_of(secret, step).encode(), code.encode()):
            return step
    return None
