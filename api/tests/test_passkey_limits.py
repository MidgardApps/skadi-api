"""Limits around the passkeys of an account."""

from authenticator import Authenticator
from factors import ask, count, turn_on
from kit import Town
from passkey_steps import add, confirm
from people import PHRASE, Json
from skadi.auth import console
from skadi.auth.models import Passkey
from skadi.auth.passkey_schemas import PasskeySetup


def test_a_key_cannot_belong_to_two_accounts(town: Town) -> None:
    """The list of an account has room for ten."""
    ana, rui, key = town.person("Ana"), town.person("Rui"), Authenticator()
    add(ana, key)
    body: Json = {"password": PHRASE}
    options = rui.send("POST", "/auth/factor/passkeys/setup", body, PasskeySetup)
    made: Json = {**key.make(options)}
    assert rui.refused("POST", "/auth/factor/passkeys", made, 409) == "passkey_known"
    for _ in range(9):
        town.pass_time(minutes=15)
        setup = ana.send("POST", "/auth/factor/passkeys/setup", confirm(ana, key), PasskeySetup)
        ana.call("POST", "/auth/factor/passkeys", {**Authenticator().make(setup)}, 201)
    town.pass_time(minutes=15)
    proof = confirm(ana, key)
    assert ana.refused("POST", "/auth/factor/passkeys/setup", proof, 409) == "too_many"


def test_a_setup_from_before_the_factor_is_over(town: Town) -> None:
    """Somebody with an open browser could have started it, and gave no proof."""
    ana = town.person("Ana")
    body: Json = {"password": PHRASE}
    options = ana.send("POST", "/auth/factor/passkeys/setup", body, PasskeySetup)
    phone = turn_on(town, ana)
    made: Json = {**Authenticator().make(options)}
    assert ana.refused("POST", "/auth/factor/passkeys", made, 422) == "passkey_refused"
    end: Json = {"password": PHRASE, "code": phone.fresh()}
    ana.call("POST", "/auth/factor/off", end, 204)
    ana.call("POST", "/auth/factor/setup", body)
    add(ana, Authenticator())
    late: Json = {"code": "123456"}
    assert ana.refused("POST", "/auth/factor/confirm", late, 409) == "no_setup"


def test_an_account_without_a_passkey_gets_no_question(town: Town) -> None:
    """Neither to confirm something nor to sign in with the code of an app."""
    ana = town.person("Ana")
    assert ana.refused("POST", "/auth/factor/proof", {}, 409) == "no_passkey"
    turn_on(town, ana)
    body: Json = {"challenge": ask(ana)}
    assert ana.refused("POST", "/auth/login/passkey/options", body, 409) == "no_passkey"
    body = {"challenge": "invented"}
    assert ana.refused("POST", "/auth/login/passkey/options", body, 401) == "challenge_over"


def test_the_operator_takes_every_method_away(town: Town) -> None:
    """For somebody who lost the device."""
    ana = town.person("Ana")
    add(ana, Authenticator())
    assert "second factor is gone" in console.run(town.app, ["reset-factor", ana.email])
    assert count(town, Passkey) == 0
    ana.sign_in()
