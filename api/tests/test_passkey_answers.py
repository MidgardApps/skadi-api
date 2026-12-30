"""Answers of a copied key, and answers that make no sense."""

import pytest

from authenticator import Authenticator
from factors import ask
from kit import Town
from passkey_steps import add, not_accepted, options_for, sign_in


def test_a_counter_that_goes_back_is_a_copy(town: Town) -> None:
    """A key that never counts says 0 each time, and works."""
    ana, key, synced = town.person("Ana"), Authenticator(counter=7), Authenticator(step=0)
    add(ana, key)
    sign_in(ana, ask(ana), key)
    challenge = ask(ana)
    for counter in (key.counter - 1, 0):
        key.counter = counter
        proof = key.sign(options_for(ana, challenge))
        assert not_accepted(ana, challenge, proof) == "wrong_passkey"
    rui = town.person("Rui")
    add(rui, synced)
    for _ in range(2):
        sign_in(rui, ask(rui), synced)


@pytest.mark.parametrize("text", ["AAAAAAAAA", "bnVsbA_bnVsbA", "WzEsMiwzXQ", "eyJhIjoxfQ"])
def test_nonsense_is_a_refusal_and_no_error(town: Town, text: str) -> None:
    """Base64 of the wrong length, and JSON of the wrong form."""
    ana, key = town.person("Ana"), Authenticator()
    add(ana, key)
    challenge = ask(ana)
    proof = key.sign(options_for(ana, challenge))
    for name in ("client_data", "authenticator_data", "signature"):
        broken = {**proof, name: text}
        assert not_accepted(ana, challenge, broken) == "wrong_passkey"
        proof = key.sign(options_for(ana, challenge))
    named = {**proof, "credential_id": "A" * 17}
    assert not_accepted(ana, challenge, named) == "wrong_passkey"
