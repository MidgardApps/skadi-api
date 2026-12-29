"""The codes of an authenticator app, and the encryption of its key."""

from datetime import UTC, datetime
from uuid import uuid4

import pytest
from pydantic import SecretStr

from skadi.auth.one_time import as_text, code_of, matching_step, new_secret, setup_address, step_of
from skadi.auth.sealing import seal, unseal

RFC_SECRET = b"12345678901234567890"


@pytest.mark.parametrize(
    ("seconds", "code"),
    [
        (59, "287082"),
        (1111111109, "081804"),
        (1111111111, "050471"),
        (1234567890, "005924"),
        (2000000000, "279037"),
        (20000000000, "353130"),
    ],
)
def test_the_examples_of_rfc_6238(seconds: int, code: str) -> None:
    """The last six digits of the published examples."""
    now = datetime.fromtimestamp(seconds, UTC)
    assert code_of(RFC_SECRET, step_of(now)) == code
    assert matching_step(RFC_SECRET, code, now, 0) == seconds // 30


def test_a_clock_may_be_one_step_away() -> None:
    """Two steps are too many, in both directions."""
    now = datetime.fromtimestamp(3000, UTC)
    fits = [
        step
        for step in range(95, 106)
        if matching_step(RFC_SECRET, code_of(RFC_SECRET, step), now, 0)
    ]
    assert fits == [99, 100, 101]


def test_a_used_step_never_fits_again() -> None:
    """Nor does an older one. The next one does (APP-AUTH-003)."""
    now = datetime.fromtimestamp(3000, UTC)
    found = [
        matching_step(RFC_SECRET, code_of(RFC_SECRET, step), now, 100) for step in (99, 100, 101)
    ]
    assert found == [None, None, 101]


def test_the_address_of_the_picture() -> None:
    """The name of an address cannot add a parameter."""
    address = setup_address(RFC_SECRET, "ana&x=1@example.org")
    assert address == (
        "otpauth://totp/Skadi:ana%26x%3D1%40example.org"
        "?secret=GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ&issuer=Skadi"
    )


def test_every_secret_is_new() -> None:
    """160 bits, which an app reads as 32 letters."""
    assert new_secret() != new_secret()
    assert len(as_text(new_secret())) == 32


def test_a_sealed_secret_belongs_to_one_account_and_one_key() -> None:
    """A row that is copied to another account opens nothing."""
    key, owner = SecretStr("a" * 32), uuid4()
    sealed = seal(key, owner, RFC_SECRET)
    assert RFC_SECRET not in sealed
    assert sealed != seal(key, owner, RFC_SECRET)
    assert unseal(key, owner, sealed) == RFC_SECRET
    assert unseal(key, uuid4(), sealed) is None
    assert unseal(SecretStr("b" * 32), owner, sealed) is None
