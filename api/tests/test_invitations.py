"""Invitations."""

from kit import Town
from people import PHRASE, Json
from skadi.teams.invitation_routes import InvitationPreview
from skadi.teams.routes import TeamView


def test_an_invited_person_without_account(town: Town) -> None:
    """The link proves the address, so there is no second mail."""
    ana = town.person("Ana")
    team = town.team(ana)
    ana.call("POST", f"{team}/invitations", {"email": "rui@example.org", "role": "admin"}, 201)
    rui = town.visitor()
    rui.email = "rui@example.org"
    token: Json = {"token": town.link(rui.email)}
    preview = rui.send("POST", "/invitations/preview", token, InvitationPreview)
    assert (preview.team, preview.role) == ("Lobos da Serra", "admin")
    account = token | {"alias": "Rui", "password": PHRASE}
    rui.call("POST", "/invitations/register", account, 204)
    rui.sign_in()
    assert rui.get(team, TeamView).role == "admin"
    assert rui.refused("POST", "/invitations/register", account, 400) == "invalid_link"


def test_an_invitation_is_for_one_address(town: Town) -> None:
    """Somebody else cannot use it, and an existing account signs in instead."""
    ana, rui, eva = town.person("Ana"), town.person("Rui"), town.person("Eva")
    team = town.team(ana)
    ana.call("POST", f"{team}/invitations", {"email": rui.email}, 201)
    token: Json = {"token": town.link(rui.email)}
    assert eva.refused("POST", "/invitations/accept", token) == "other_address"
    account = token | {"alias": "Rui", "password": PHRASE}
    assert eva.refused("POST", "/invitations/register", account, 409) == "account_exists"
    rui.call("POST", "/invitations/accept", token)
    again: Json = {"email": rui.email}
    assert ana.refused("POST", f"{team}/invitations", again, 409) == "already_member"
