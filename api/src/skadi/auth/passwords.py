"""Password hashes of accounts. The password of a vault never reaches this service."""

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from skadi.auth.common import is_common
from skadi.auth.hash_pool import MEMORY_KIB, POOL
from skadi.errors import ApiError

# The parameters are written out, so a new release of the library cannot change them.
_HASHER = PasswordHasher(time_cost=3, memory_cost=MEMORY_KIB, parallelism=4)
# Checked when an account does not exist, so both cases take the same time.
NOBODY = _HASHER.hash("nobody")


def hash_password(password: str) -> str:
    """Hash a new password with Argon2id. One that many people use is refused."""
    if is_common(password):
        title = "Muita gente usa esta palavra-passe. Escolhe outra, por exemplo quatro palavras."
        raise ApiError(422, "common_password", title)
    POOL.hold()
    try:
        return _HASHER.hash(password)
    finally:
        POOL.release()


def password_matches(stored: str | None, password: str) -> bool:
    """Compare a password with a stored hash, which may be missing."""
    POOL.hold()
    try:
        _HASHER.verify(stored or NOBODY, password)
    except (VerificationError, InvalidHashError):
        return False
    finally:
        POOL.release()
    return stored is not None
