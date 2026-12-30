"""The vectors of protocol 2: every message needs a P-256 and an ML-KEM-768 secret."""

import json
from dataclasses import replace

import pytest
from cryptography.exceptions import InvalidTag

import reference as ref
import vectors
import vectors_2

NAMES = ("team_key", "envelope", "refund")


def _example(name: str) -> tuple[ref.Hybrid, bytes, bytes, ref.SealedTwice]:
    """Return one example with its message."""
    receiver, plaintext, bound = vectors_2.examples()[name]
    return receiver, plaintext, bound, vectors_2.seal(name, receiver, plaintext, bound)


def test_the_committed_vectors_are_reproduced() -> None:
    """Every value equals the file."""
    built = json.dumps(vectors_2.build(), indent=2, ensure_ascii=False) + "\n"
    assert vectors_2.TARGET.read_text(encoding="utf-8") == built


def test_both_libraries_make_the_same_public_key() -> None:
    """The seed is the private key of FIPS 203, so any library can use it."""
    for keys, made in (
        (vectors_2.admin(), vectors_2.MADE.admin),
        (vectors_2.team(), vectors_2.MADE.team),
    ):
        assert ref.b64(keys.public()[1]) == made.public_key


@pytest.mark.parametrize("name", NAMES)
def test_the_receiver_opens_the_message(name: str) -> None:
    """Both keys together open it."""
    receiver, plaintext, bound, message = _example(name)
    assert ref.unseal_twice(receiver, message, bound) == plaintext


@pytest.mark.parametrize("name", NAMES)
def test_one_right_key_is_not_enough(name: str) -> None:
    """Whoever breaks only one of the two methods reads nothing."""
    receiver, _, bound, message = _example(name)
    others = (
        replace(receiver, curve=ref.private_key(0x5EED0099)),
        replace(receiver, lattice=ref.lattice_key(bytes(64))),
    )
    for other in others:
        with pytest.raises(InvalidTag):
            ref.unseal_twice(other, message, bound)


@pytest.mark.parametrize("name", NAMES)
def test_every_part_of_a_message_counts(name: str) -> None:
    """A swapped KEM ciphertext, another context, or the context of protocol 1 does not open."""
    receiver, _, bound, message = _example(name)
    public = receiver.lattice.public_key()
    with pytest.raises(InvalidTag):
        ref.unseal_twice(receiver, replace(message, kem_ciphertext=public.encapsulate()[1]), bound)
    for wrong in (bound.replace(b"/2\n", b"/1\n", 1), bound + b"x"):
        with pytest.raises(InvalidTag):
            ref.unseal_twice(receiver, message, wrong)


def test_a_fresh_message_opens() -> None:
    """Without fixed values, the library chooses its own random bytes."""
    team = vectors_2.team()
    message = ref.seal_twice(team.public(), b"x", b"y", ref.private_key(7), bytes(12))
    assert ref.unseal_twice(team, message, b"y") == b"x"


def test_a_fingerprint_covers_both_keys() -> None:
    """Whoever swaps one of the two keys shows another text."""
    point, lattice = vectors_2.team().public()
    other = vectors_2.admin().public()
    texts = {
        ref.fingerprint_twice("team", vectors.TEAM, keys)
        for keys in ((point, lattice), (other[0], lattice), (point, other[1]))
    }
    assert len(texts) == 3
    assert ref.fingerprint(vectors.TEAM, point) not in texts
