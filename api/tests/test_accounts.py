"""Accounts: registration, mail links, passwords, and deletion."""

import pytest
from sqlalchemy.orm import Session

from kit import Town
from people import PHRASE, Json
from skadi.auth import accounts
from skadi.auth.models import User
from skadi.auth.schemas import Me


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
    assert {(mail.to, mail.subject) for mail in town.world.mails[-2:]} == {
        ("ana@example.org", "Já tens uma conta na Skadi"),
        ("rui@example.org", "Confirma o teu endereço"),
    }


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
