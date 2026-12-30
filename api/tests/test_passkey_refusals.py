"""Answers that no passkey of this account gave to this question."""

from collections.abc import Callable

import pytest

from authenticator import Authenticator
from factors import ask, count
from kit import Town
from passkey_steps import add, not_accepted, options_for, sign_in
from people import PHRASE, Json
from skadi.auth.models import AuthSession, PasskeyChallenge
from skadi.auth.passkey_schemas import PasskeyOptions, PasskeySetup

_WRONG: dict[str, Callable[[Authenticator], None]] = {
    "another page": lambda key: setattr(key, "origin", "https://testserver.example"),
    "another site": lambda key: setattr(key, "site", "example.org"),
    "a page inside another one": lambda key: setattr(key, "inside", True),
    "nobody touched it": lambda key: setattr(key, "flags", 0),
}


@pytest.mark.parametrize("way", _WRONG)
def test_a_wrong_place_isnot_accepted(town: Town, way: str) -> None:
    """When it is added, and when it signs in. No session is opened."""
    ana, bad, key = town.person("Ana"), Authenticator(), Authenticator()
    _WRONG[way](bad)
    body: Json = {"password": PHRASE}
    options = ana.send("POST", "/auth/factor/passkeys/setup", body, PasskeySetup)
    made: Json = {**bad.make(options)}
    assert ana.refused("POST", "/auth/factor/passkeys", made, 422) == "passkey_refused"
    add(ana, key)
    _WRONG[way](key)
    challenge, before = ask(ana), count(town, AuthSession)
    proof = key.sign(options_for(ana, challenge))
    assert not_accepted(ana, challenge, proof) == "wrong_passkey"
    assert count(town, AuthSession) == before


def test_another_key_or_another_kind_of_answer_isnot_accepted(town: Town) -> None:
    """The name of a key that is known does not help without the key."""
    ana, rui, key, theirs = (*map(town.person, ("Ana", "Rui")), Authenticator(), Authenticator())
    add(ana, key)
    add(rui, theirs)
    challenge = ask(ana)
    forged = Authenticator(name=key.name, counter=5)
    assert not_accepted(ana, challenge, forged.sign(options_for(ana, challenge))) == "wrong_passkey"
    assert not_accepted(ana, challenge, theirs.sign(options_for(ana, challenge))) == "wrong_passkey"
    kind = key.sign(options_for(ana, challenge), "webauthn.create")
    assert not_accepted(ana, challenge, kind) == "wrong_passkey"
    sign_in(ana, challenge, key)


def test_an_answer_works_once_and_for_five_minutes(town: Town) -> None:
    """Also when the sign-in itself is new."""
    ana, key = town.person("Ana"), Authenticator(step=0)
    add(ana, key)
    first, second = ask(ana), ask(ana)
    proof = key.sign(options_for(ana, first))
    body: Json = {"challenge": first, "passkey": proof}
    ana.call("POST", "/auth/login/passkey", body)
    ana.csrf = ""
    assert not_accepted(ana, second, proof) == "wrong_passkey"
    late = key.sign(options_for(ana, second))
    town.pass_time(minutes=5)
    assert not_accepted(ana, ask(ana), late) == "wrong_passkey"
    town.pass_time(hours=1)
    town.work()
    assert count(town, PasskeyChallenge) == 0


def test_an_answer_counts_only_for_its_purpose_and_its_account(town: Town) -> None:
    """A page that asks for a confirmation cannot use it to sign in, and the reverse."""
    ana, rui, key = town.person("Ana"), town.person("Rui"), Authenticator()
    add(ana, key)
    add(rui, Authenticator())
    options = ana.send("POST", "/auth/factor/proof", {}, PasskeyOptions)
    theirs = rui.send("POST", "/auth/factor/proof", {}, PasskeyOptions)
    off: Json = {"password": PHRASE, "passkey": key.sign(theirs)}
    assert ana.refused("POST", "/auth/factor/off", off) == "wrong_passkey"
    challenge = ask(ana)
    assert not_accepted(ana, challenge, key.sign(options)) == "wrong_passkey"
    invented = PasskeyOptions(challenge="x" * 43, rp_id="testserver", credential_ids=[])
    assert not_accepted(ana, challenge, key.sign(invented)) == "wrong_passkey"
