"""Only the person who proves an address chooses the password of its account."""

from kit import Town
from people import PHRASE, Json
from test_passwords import NEW


def _registration(email: str, alias: str = "Ana") -> Json:
    """Return the body of a registration."""
    return {"email": email, "alias": alias, "password": PHRASE}


def test_the_owner_of_the_address_chooses_the_password(town: Town) -> None:
    """A stranger who registered the address first cannot sign in after the owner confirms it."""
    stranger, owner = town.visitor(), town.visitor()
    stranger.email = owner.email = "ana@example.org"
    stranger.call("POST", "/auth/register", _registration(owner.email), 202)
    body: Json = {"token": town.link(owner.email), "password": NEW}
    owner.call("POST", "/auth/verify", body, 204)
    login: Json = {"email": owner.email, "password": PHRASE}
    assert stranger.refused("POST", "/auth/login", login, 401) == "invalid_credentials"
    owner.sign_in(NEW)


def test_a_confirmation_without_a_password_leaves_none(town: Town) -> None:
    """An older app sends only the token. The owner then asks for a new password."""
    ana = town.visitor()
    ana.email = "ana@example.org"
    ana.call("POST", "/auth/register", _registration(ana.email), 202)
    ana.call("POST", "/auth/verify", {"token": town.link(ana.email)}, 204)
    login: Json = {"email": ana.email, "password": PHRASE}
    assert ana.refused("POST", "/auth/login", login, 401) == "invalid_credentials"
    ana.call("POST", "/auth/password/forgot", {"email": ana.email}, 202)
    body: Json = {"token": town.link(ana.email), "password": NEW}
    ana.call("POST", "/auth/password/reset", body, 204)
    ana.sign_in(NEW)


def test_an_old_confirmation_does_not_touch_a_password(town: Town) -> None:
    """A reset proves the address too, so the first link stops working."""
    ana = town.visitor()
    ana.email = "ana@example.org"
    ana.call("POST", "/auth/register", _registration(ana.email), 202)
    first = town.link(ana.email)
    ana.call("POST", "/auth/password/forgot", {"email": ana.email}, 202)
    body: Json = {"token": town.link(ana.email), "password": NEW}
    ana.call("POST", "/auth/password/reset", body, 204)
    assert ana.refused("POST", "/auth/verify", {"token": first}, 400) == "invalid_link"
    ana.sign_in(NEW)
