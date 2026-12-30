"""Passwords that many people use, so somebody who guesses tries them first."""

import hashlib
import unicodedata
from bisect import bisect_left
from functools import cache
from pathlib import Path

# The first bytes of the SHA-256 of each entry, sorted. The list has only entries of 12 characters
# or more, because a shorter password is refused anyway. REUSE.toml names the source.
_FILE = Path(__file__).with_name("common_passwords.bin")
_WIDTH = 6


@cache
def _hashes() -> bytes:
    """Read the list once for each process."""
    return _FILE.read_bytes()


def is_common(password: str) -> bool:
    """Tell whether a password is in the list. Capital letters make no difference."""
    plain = unicodedata.normalize("NFKC", password).casefold()
    wanted = hashlib.sha256(plain.encode()).digest()[:_WIDTH]
    known = _hashes()
    places = range(len(known) // _WIDTH)
    at = bisect_left(places, wanted, key=lambda n: known[n * _WIDTH : (n + 1) * _WIDTH])
    return known[at * _WIDTH : (at + 1) * _WIDTH] == wanted
