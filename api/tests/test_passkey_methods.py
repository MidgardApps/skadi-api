"""An account with several methods, and what happens when one goes."""

import reference as ref
from authenticator import Authenticator
from factors import turn_on
from kit import Town
from passkey_steps import add, confirm, last_mail, methods_of
from people import PHRASE, Json
from skadi.auth.passkey_schemas import PasskeySetup
from skadi.auth.schemas import FactorView


def test_a_second_method_needs_the_first(town: Town) -> None:
    """Otherwise an open browser and the password would be enough to add a key of a thief."""
    ana, key = town.person("Ana"), Authenticator()
    phone = turn_on(town, ana)
    alone: Json = {"password": PHRASE}
    assert ana.refused("POST", "/auth/factor/passkeys/setup", alone) == "code_needed"
    town.pass_time(minutes=15)
    assert add(ana, key, code=phone.fresh()) == []
    assert methods_of(ana) == (True, True, ["Telemóvel"], 10)
    assert last_mail(town) == "Segundo fator alterado"
    ana.call("POST", "/auth/factor/app/remove", confirm(ana, key), 204)
    assert methods_of(ana) == (True, False, ["Telemóvel"], 10)
    town.pass_time(minutes=15)
    assert ana.refused("POST", "/auth/factor/setup", alone) == "code_needed"
    ana.call("POST", "/auth/factor/setup", confirm(ana, key))


def test_the_last_method_that_goes_turns_the_factor_off(town: Town) -> None:
    """With its codes, and with a mail."""
    ana, first, second = town.person("Ana"), Authenticator(), Authenticator()
    add(ana, first)
    town.pass_time(minutes=1)
    options = ana.send("POST", "/auth/factor/passkeys/setup", confirm(ana, first), PasskeySetup)
    assert options.credential_ids == [ref.b64(first.name)]
    ana.call("POST", "/auth/factor/passkeys", {**second.make(options, "Chave USB")}, 201)
    rows = ana.get("/auth/factor", FactorView).passkeys
    assert [row.name for row in rows] == ["Telemóvel", "Chave USB"]
    path = "/auth/factor/passkeys/{}/remove"
    ana.call("POST", path.format(rows[0].id), confirm(ana, first), 204)
    assert methods_of(ana) == (True, False, ["Chave USB"], 10)
    ana.refused("POST", path.format(rows[0].id), confirm(ana, second), 404)
    ana.call("POST", path.format(rows[1].id), confirm(ana, second), 204)
    assert methods_of(ana) == (False, False, [], 0)
    assert last_mail(town) == "Segundo fator desligado"
    ana.sign_in()


def test_removing_an_app_that_is_not_there_changes_nothing(town: Town) -> None:
    """The passkey stays, and nobody gets a mail."""
    ana, key = town.person("Ana"), Authenticator()
    add(ana, key)
    before = last_mail(town), len(town.world.mails)
    ana.call("POST", "/auth/factor/app/remove", confirm(ana, key), 204)
    assert (last_mail(town), len(town.world.mails)) == before
    assert methods_of(ana) == (True, False, ["Telemóvel"], 10)
