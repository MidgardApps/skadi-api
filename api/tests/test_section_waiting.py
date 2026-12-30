"""An invitation into a section that waits while the team changes."""

from pydantic import TypeAdapter

from kit import Town
from people import Person
from sections import add, inside, into
from skadi.teams.invitation_routes import InvitationView
from skadi.teams.routes import TeamView

_OPEN = TypeAdapter(list[InvitationView])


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
    (row,) = _OPEN.validate_json(ana.call("GET", f"{team}/invitations").content)
    assert (row.section_id, row.section_role) == (None, None)
    zoe.call("POST", "/invitations/accept", {"token": town.link(zoe.email)})
    assert zoe.get(team, TeamView).leads == []


def _waiting(town: Town, role: str) -> tuple[Person, Person, str, str]:
    """Return an admin, a person with an open invitation into a section, the team, the section."""
    ana, zoe = town.person("Ana"), town.person("Zoe")
    team = town.team(ana)
    trail = add(ana, team, "Trail")
    ana.call("POST", f"{team}/invitations", into(trail, zoe.email, section_role=role), 201)
    return ana, zoe, team, trail
