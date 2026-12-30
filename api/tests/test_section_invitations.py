"""Invitations into a section, by its own admins and by those of the team."""

from pydantic import TypeAdapter

from kit import Town
from people import PHRASE, Json, Person
from sections import add, club, ident, inside
from skadi.teams.invitation_routes import InvitationPreview, InvitationView
from skadi.teams.routes import TeamView

_OPEN = TypeAdapter(list[InvitationView])


def _open(person: Person, team: str) -> dict[str, InvitationView]:
    """Return the open invitations by address."""
    rows = _OPEN.validate_json(person.call("GET", f"{team}/invitations").content)
    return {row.email: row for row in rows}


def _into(section: str, email: str, **more: str) -> Json:
    """Return an invitation into a section."""
    return {"email": email, "section_id": ident(section), **more}


def test_an_admin_of_a_section_invites_into_it(town: Town) -> None:
    """The person comes into the team and the section at once, also as an admin of the section."""
    _, rui, _, team, trail = club(town)
    body = _into(trail, "zoe@example.org", section_role="admin")
    made = rui.send("POST", f"{team}/invitations", body, InvitationView, 201)
    assert (made.role, str(made.section_id), made.section_role) == (
        "athlete",
        ident(trail),
        "admin",
    )
    zoe = town.visitor()
    zoe.email = "zoe@example.org"
    token: Json = {"token": town.link(zoe.email)}
    assert "a secção Trail da equipa Lobos da Serra" in town.world.mails[-1].text
    seen = zoe.send("POST", "/invitations/preview", token, InvitationPreview)
    assert (seen.team, seen.section, seen.section_role) == ("Lobos da Serra", "Trail", "admin")
    account: Json = {**token, "alias": "Zoe", "password": PHRASE}
    zoe.call("POST", "/invitations/register", account, 204)
    zoe.sign_in()
    view = zoe.get(team, TeamView)
    assert (view.role, [str(one) for one in view.leads]) == ("athlete", [ident(trail)])


def test_an_admin_of_a_section_stays_in_it(town: Town) -> None:
    """No invitation without the section, into another one, or to manage the team."""
    ana, rui, _, team, trail = club(town)
    road = add(ana, team, "Estrada", "road")
    path = f"{team}/invitations"
    closed: tuple[Json, ...] = (
        {"email": "z@example.org"},
        _into(road, "z@example.org"),
        _into(trail, "z@example.org", role="admin"),
    )
    for body in closed:
        assert rui.refused("POST", path, body) == "admin_only"
    ana.call("POST", path, _into(road, "road@example.org"), 201)
    ana.call("POST", path, {"email": "team@example.org", "role": "admin"}, 201)
    ana.call("POST", path, _into(trail, "boss@example.org", role="admin"), 201)
    rui.call("POST", path, _into(trail, "trail@example.org"), 201)
    assert set(_open(rui, team)) == {"trail@example.org"}
    everything = _open(ana, team)
    assert len(everything) == 4
    for email in ("road@example.org", "team@example.org", "boss@example.org"):
        assert rui.refused("DELETE", f"{path}/{everything[email].id}") == "admin_only"
        assert rui.refused("POST", path, _into(trail, email), 409) == "already_invited"
    rui.call("DELETE", f"{path}/{everything['trail@example.org'].id}", status=204)
    town.pass_time(days=15)
    rui.sign_in()
    rui.call("POST", path, _into(trail, "team@example.org"), 201)


def test_accepting_takes_nothing_away(town: Town) -> None:
    """Somebody who came into the section in the meantime keeps the role there."""
    ana, zoe, team, trail = _waiting(town, "athlete")
    ana.call("PUT", f"{team}/members/{zoe.id}", {"role": "athlete"}, 404)
    zoe.call("POST", "/invitations/accept", {"token": town.link(zoe.email)})
    assert inside(ana, trail) == {"Zoe": "athlete"}


def test_a_deleted_section_leaves_an_invitation_into_the_team(town: Town) -> None:
    """The person joins the team, and the invitation no longer names a section."""
    ana, zoe, team, trail = _waiting(town, "admin")
    ana.call("DELETE", trail, status=204)
    (row,) = _open(ana, team).values()
    assert (row.section_id, row.section_role) == (None, None)
    zoe.call("POST", "/invitations/accept", {"token": town.link(zoe.email)})
    assert zoe.get(team, TeamView).leads == []


def _waiting(town: Town, role: str) -> tuple[Person, Person, str, str]:
    """Return an admin, a person with an open invitation into a section, the team, the section."""
    ana, zoe = town.person("Ana"), town.person("Zoe")
    team = town.team(ana)
    trail = add(ana, team, "Trail")
    ana.call("POST", f"{team}/invitations", _into(trail, zoe.email, section_role=role), 201)
    return ana, zoe, team, trail
