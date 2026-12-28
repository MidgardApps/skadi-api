"""The owner of a team, and what only the owner may do."""

from pydantic import TypeAdapter

from kit import Town
from people import Json, Person
from skadi.teams.member_routes import MemberView
from skadi.teams.routes import TeamView

_MEMBERS = TypeAdapter(list[MemberView])
_ADMIN: Json = {"role": "admin"}
_ATHLETE: Json = {"role": "athlete"}


def _owners(person: Person, team: str) -> list[str]:
    """Return who owns the team, as a member sees it."""
    rows = _MEMBERS.validate_json(person.call("GET", f"{team}/members").content)
    return [row.alias for row in rows if row.owner]


def _two_admins(town: Town) -> tuple[Person, Person, str]:
    """Return the owner, another admin, and their team."""
    ana, rui = town.person("Ana"), town.person("Rui")
    team = town.team(ana)
    town.pass_time(hours=1)
    ana.call("POST", f"{team}/invitations", {"email": rui.email, **_ADMIN}, 201)
    rui.call("POST", "/invitations/accept", {"token": town.link(rui.email)})
    return ana, rui, team


def test_only_the_owner_ends_an_admin(town: Town) -> None:
    """An admin can still step down, and nobody can end the owner."""
    ana, rui, team = _two_admins(town)
    assert (ana.get(team, TeamView).owner, rui.get(team, TeamView).owner) == (True, False)
    eva = town.person("Eva")
    rui.call("POST", f"{team}/invitations", {"email": eva.email, "role": "admin"}, 201)
    eva.call("POST", "/invitations/accept", {"token": town.link(eva.email)})
    for person in (ana, eva):
        path = f"{team}/members/{person.id}"
        assert rui.refused("PUT", path, _ATHLETE) == "owner_only"
        assert rui.refused("DELETE", path) == "owner_only"
    ana.call("PUT", f"{team}/members/{eva.id}", _ATHLETE, 204)
    rui.call("PUT", f"{team}/members/{rui.id}", _ATHLETE, 204)
    assert _owners(rui, team) == ["Ana"]


def test_the_owner_passes_the_team_on(town: Town) -> None:
    """Only to an admin, and then the old owner is an admin like the others."""
    ana, rui, team = _two_admins(town)
    eva = town.person("Eva")
    ana.call("POST", f"{team}/invitations", {"email": eva.email}, 201)
    eva.call("POST", "/invitations/accept", {"token": town.link(eva.email)})
    mine: Json = {"user_id": str(rui.id)}
    assert rui.refused("PUT", f"{team}/owner", mine) == "owner_only"
    assert eva.refused("PUT", f"{team}/owner", mine) == "admin_only"
    for person in (eva, town.person("Zé")):
        wrong: Json = {"user_id": str(person.id)}
        assert ana.refused("PUT", f"{team}/owner", wrong, 422) == "not_an_admin"
    ana.call("PUT", f"{team}/owner", mine, 204)
    assert _owners(ana, team) == ["Rui"]
    assert ana.refused("PUT", f"{team}/owner", {"user_id": str(ana.id)}) == "owner_only"
