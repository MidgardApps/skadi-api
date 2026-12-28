"""Accounts: registration, mail links, passwords, and deletion."""

import pytest
from sqlalchemy.orm import Session

from kit import Town
from people import PHRASE, Json
from skadi.auth import accounts
from skadi.auth.models import User
from skadi.auth.schemas import Me
from test_passwords import NEW


def _registration(email: str, alias: str = "Ana") -> Json:
    """Return the body of a registration."""
    return {"email": email, "alias": alias, "password": PHRASE}


def test_an_account_works_after_its_address_is_proved(town: Town) -> None:
    """Before that, the right password sends a new link."""
    ana = town.visitor()
    ana.email = "ana@example.org"
    ana.call("POST", "/auth/register", _registration(ana.email), 202)
    first = town.link(ana.email)
    login: Json = {"email": ana.email, "password": PHRASE}
    assert ana.refused("POST", "/auth/login", login) == "email_not_verified"
    second = town.link(ana.email)
    assert first != second
    assert ana.refused("POST", "/auth/verify", {"token": first}, 400) == "invalid_link"
    ana.call("POST", "/auth/verify", {"token": second, "password": PHRASE}, 204)
    assert ana.refused("POST", "/auth/verify", {"token": second}, 400) == "invalid_link"
    ana.sign_in()
    assert ana.get("/auth/me", Me).alias == "Ana"


def test_registration_does_not_tell_who_has_an_account(town: Town) -> None:
    """Both replies are equal. The owner of the address gets a mail."""
    town.person("Ana")
    visitor = town.visitor()
    known = visitor.call("POST", "/auth/register", _registration("ANA@example.org"), 202)
    unknown = visitor.call("POST", "/auth/register", _registration("rui@example.org"), 202)
    assert known.content == unknown.content
    town.work()
    assert [mail.subject for mail in town.world.mails[-2:]] == [
        "Já tens uma conta na Skadi",
        "Confirma o teu endereço",
    ]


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


def test_two_registrations_at_once_both_get_the_same_reply(
    town: Town, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The second one does not see the first until it writes."""
    town.visitor().call("POST", "/auth/register", _registration("ana@example.org"), 202)
    look, seen = accounts.find_user, list[str]()

    def late(db: Session, email: str) -> User | None:
        seen.append(email)
        return None if len(seen) == 1 else look(db, email)

    monkeypatch.setattr(accounts, "find_user", late)
    town.visitor().call("POST", "/auth/register", _registration("ana@example.org"), 202)
    assert len(seen) == 2


def test_registration_can_be_closed(town: Town) -> None:
    """Then only invited people get an account."""
    town.app.settings.registration_open = False
    try:
        body = _registration("ana@example.org")
        code = town.visitor().refused("POST", "/auth/register", body)
    finally:
        town.app.settings.registration_open = True
    assert code == "registration_closed"
