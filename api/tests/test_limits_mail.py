"""Limits on the mails that an account, an admin, or a sign-in can cause."""

import pytest

from kit import Town
from people import PHRASE, Json
from skadi.auth import throttle
from skadi.teams import invitation_routes


def test_a_sign_in_sends_only_a_few_links(town: Town) -> None:
    """An address that nobody confirmed gets no endless mail from somebody who knows its password."""
    ana = town.visitor()
    ana.email = "ana@example.org"
    body: Json = {"email": ana.email, "alias": "Ana", "password": PHRASE}
    ana.call("POST", "/auth/register", body, 202)
    town.work()
    login: Json = {"email": ana.email, "password": PHRASE}
    for _ in range(2):
        for _ in range(4):
            assert ana.refused("POST", "/auth/login", login) == "email_not_verified"
            town.work()
        town.pass_time(minutes=16)
    # The registration counts too.
    assert len(town.world.mails) == throttle.MAIL_ADDRESS.attempts


def test_invitations_to_one_address_are_limited(town: Town) -> None:
    """An admin cannot fill the mailbox of a stranger, and the stranger can still ask for a reset."""
    ana = town.person("Ana")
    team = town.team(ana)
    body: Json = {"email": "rui@example.org"}
    for _ in range(5):
        ana.call("POST", f"{team}/invitations", body, 201)
    refused = ana.refused("POST", f"{team}/invitations", body, 429)
    assert refused == "too_many_attempts"
    town.visitor().call("POST", "/auth/password/forgot", body, 202)
    ana.call("POST", f"{team}/invitations", {"email": "eva@example.org"}, 201)


def test_invitations_of_one_admin_are_limited(town: Town, monkeypatch: pytest.MonkeyPatch) -> None:
    """Many addresses count together."""
    limit = throttle.Limit("invite-sender", 2, throttle.INVITE_SENDER.window)
    monkeypatch.setattr(invitation_routes, "INVITE_SENDER", limit)
    ana = town.person("Ana")
    team = town.team(ana)
    for number in range(2):
        ana.call("POST", f"{team}/invitations", {"email": f"p{number}@example.org"}, 201)
    body: Json = {"email": "p3@example.org"}
    assert ana.refused("POST", f"{team}/invitations", body, 429) == "too_many_attempts"
