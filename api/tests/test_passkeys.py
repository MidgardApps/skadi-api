"""A passkey as second factor: add it, sign in, and confirm."""

import hashlib

import reference as ref
from authenticator import Authenticator
from factors import answer, ask, count, same_address
from kit import Town
from passkey_steps import add, confirm, last_mail, methods_of, options_for, sign_in
from people import PHRASE, Json
from skadi.auth.models import Passkey, PasskeyChallenge, RecoveryCode
from skadi.auth.passkey_schemas import PasskeySetup
from skadi.auth.schemas import FactorView, SignedIn


def test_the_first_passkey_turns_the_factor_on(town: Town) -> None:
    """The same as with an app: other sessions end, and the codes for the paper come once."""
    ana, other = town.person("Ana"), town.visitor()
    other.email = ana.email
    other.sign_in()
    codes = add(ana, Authenticator())
    assert len(set(codes)) == 10
    assert methods_of(ana) == (True, False, ["Telemóvel"], 10)
    assert other.refused("GET", "/auth/me", status=401) == "unauthenticated"
    assert last_mail(town) == "Segundo fator ligado"
    assert count(town, PasskeyChallenge) == 0


def test_a_sign_in_with_a_passkey(town: Town) -> None:
    """The answer of the password says which methods there are."""
    ana, key = town.person("Ana"), Authenticator()
    codes = add(ana, key)
    login: Json = {"email": ana.email, "password": PHRASE}
    ana.csrf = ""
    first = ana.send("POST", "/auth/login", login, SignedIn)
    assert (first.tokens, first.methods) == (None, ["passkey"])
    assert first.challenge is not None
    assert options_for(ana, first.challenge).credential_ids == [ref.b64(key.name)]
    assert sign_in(ana, first.challenge, key).tokens is None
    assert ana.get("/auth/factor", FactorView).passkeys[0].last_used_at == town.world.now
    phone = same_address(town, ana)
    assert sign_in(phone, ask(phone, "mobile"), key).tokens is not None
    # The page of before knows only codes, and the paper works there.
    answer(ana, ask(ana), codes[0])


def test_a_confirmation_with_a_passkey(town: Town) -> None:
    """Everything that asks for a code takes a passkey too."""
    ana, rui, key = town.person("Ana"), town.person("Rui"), Authenticator()
    team = town.team(ana, rui)
    ana.call("PUT", f"{team}/members/{rui.id}", {"role": "admin"}, 204)
    add(ana, key)
    alone: Json = {"password": PHRASE}
    assert ana.refused("POST", "/auth/factor/recovery-codes", alone) == "code_needed"
    ana.call("POST", "/auth/factor/recovery-codes", confirm(ana, key))
    body: Json = {**confirm(ana, key), "user_id": str(rui.id)}
    ana.call("PUT", f"{team}/owner", body, 204)
    ana.call("POST", "/auth/me/delete", confirm(ana, key), 204)
    assert [count(town, table) for table in (Passkey, RecoveryCode, PasskeyChallenge)] == [0, 0, 0]


def test_the_handle_is_not_the_one_of_the_vault(town: Town) -> None:
    """A device keeps one passkey for each user of a site, and the vault uses the account id."""
    ana = town.person("Ana")
    body: Json = {"password": PHRASE}
    options = ana.send("POST", "/auth/factor/passkeys/setup", body, PasskeySetup)
    expected = hashlib.sha256(f"skadi/factor-handle/1\n{ana.id}".encode()).digest()
    assert options.user_handle == ref.b64(expected)
    assert ref.unb64(options.user_handle) != str(ana.id).encode()
    assert options.rp_id == "testserver"
    assert options.algorithms[0] == -7
