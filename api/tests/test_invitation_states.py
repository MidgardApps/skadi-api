"""What an admin sees of the invitations that nobody has accepted."""

from pydantic import TypeAdapter

from kit import Town
from people import Json, Person
from skadi.teams.invitation_routes import InvitationView

INVITATIONS = TypeAdapter(list[InvitationView])


def test_invitations_are_listed_revoked_and_expire(town: Town) -> None:
    """A revoked or old link opens nothing, and its mail is not sent."""
    ana = town.person("Ana")
    team = town.team(ana)
    for name in ("rui", "eva"):
        ana.call("POST", f"{team}/invitations", {"email": f"{name}@example.org"}, 201)
    reply = ana.call("GET", f"{team}/invitations")
    eva, rui = INVITATIONS.validate_json(reply.content)
    ana.call("DELETE", f"{team}/invitations/{eva.id}", status=204)
    assert ana.refused("DELETE", f"{team}/invitations/{eva.id}", status=404) == "not_found"
    town.work()
    assert town.world.mails[-1].to == rui.email
    assert "eva@example.org" not in {mail.to for mail in town.world.mails}
    token: Json = {"token": town.link(rui.email)}
    town.pass_time(days=15)
    ana.sign_in()
    assert ana.refused("POST", "/invitations/accept", token, 400) == "invalid_link"
    assert _states(ana, team) == {rui.email: "expired"}
    town.pass_time(days=30)
    town.work()
    ana.sign_in()
    assert _states(ana, team) == {}


def test_an_admin_sees_what_happened_to_the_mail(town: Town) -> None:
    """A mail that nobody takes counts as failed after the last attempt, and a new one can leave."""
    ana = town.person("Ana")
    team = town.team(ana)
    rui: Json = {"email": "rui@example.org"}
    ana.call("POST", f"{team}/invitations", rui, 201)
    assert _states(ana, team) == {"rui@example.org": "sending"}
    town.world.mail_works = False
    town.work()
    assert _states(ana, team) == {"rui@example.org": "sending"}
    for _ in range(5):
        town.pass_time(hours=3)
        town.work()
    town.world.mail_works = True
    ana.sign_in()
    assert _states(ana, team) == {"rui@example.org": "failed"}
    ana.call("POST", f"{team}/invitations", rui, 201)
    town.work()
    assert _states(ana, team) == {"rui@example.org": "sent"}
    ana.call("POST", f"{team}/invitations", {"email": "eva@example.org"}, 201)
    assert _states(ana, team) == {"eva@example.org": "sending", "rui@example.org": "sent"}


def _states(admin: Person, team: str) -> dict[str, str]:
    """Return the state of each invitation by its address."""
    rows = INVITATIONS.validate_json(admin.call("GET", f"{team}/invitations").content)
    return {row.email: row.state for row in rows}
