"""How an app admin brings people in and helps them back in."""

import pytest

from admins import keeper
from kit import Town
from people import PHRASE, Json


def test_a_password_link_reaches_only_the_owner(town: Town) -> None:
    """The admin gets an empty answer. An account that was never confirmed gets its first link."""
    admin, ana = keeper(town), town.person("Ana")
    reply = admin.person.call("POST", f"/admin/accounts/{ana.id}/password-link", None, 202)
    assert reply.content == b"null"
    town.work()
    mail = town.world.mails[-1]
    assert (mail.to, mail.subject) == (ana.email, "Nova palavra-passe")
    new: Json = {"token": town.link(ana.email), "password": "outra frase bem longa"}
    ana.call("POST", "/auth/password/reset", new, 204)
    rui = town.visitor()
    rui.email = "rui@example.org"
    rui.call("POST", "/auth/register", {"email": rui.email, "password": PHRASE}, 202)
    waiting = admin.find(rui)
    assert (waiting.state, waiting.last_seen_at) == ("unconfirmed", None)
    town.work()
    admin.person.call("POST", f"/admin/accounts/{waiting.id}/password-link", None, 202)
    town.work()
    assert town.world.mails[-1].subject == "Confirma o teu endereço"


def test_somebody_new_is_invited_to_create_a_team(town: Town) -> None:
    """An address that has an account already says so, because only an app admin sees it."""
    admin = keeper(town)
    body = admin.proof(email="rita@example.org", alias="Rita")
    admin.person.call("POST", "/admin/accounts", body, 202)
    rita = town.visitor()
    rita.email = "rita@example.org"
    proof: Json = {"token": town.link(rita.email), "password": PHRASE}
    rita.call("POST", "/auth/verify", proof, 204)
    rita.sign_in()
    assert admin.find(rita).may_create_teams
    again = admin.proof(email="rita@example.org")
    assert admin.person.refused("POST", "/admin/accounts", again, 409) == "account_exists"


@pytest.mark.parametrize("allowed", [True, False])
def test_the_permission_for_teams_is_given_and_taken(town: Town, *, allowed: bool) -> None:
    """It counts where registration is closed."""
    admin, ana = keeper(town), town.person("Ana")
    path = f"/admin/accounts/{ana.id}/teams"
    admin.person.call("PUT", path, admin.proof(allowed=allowed), 204)
    assert admin.find(ana).may_create_teams is allowed
