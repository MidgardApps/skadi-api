"""The owner of a team goes."""

from pydantic import TypeAdapter

from kit import Town
from people import PHRASE, Json, Person
from skadi.teams.member_routes import MemberView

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


def test_an_owner_who_leaves_gives_the_team_to_the_oldest_admin(town: Town) -> None:
    """By stepping down, by leaving, or with the whole account."""
    ana, rui, team = _two_admins(town)
    town.pass_time(hours=1)
    eva = town.person("Eva")
    ana.call("POST", f"{team}/invitations", {"email": eva.email, "role": "admin"}, 201)
    eva.call("POST", "/invitations/accept", {"token": town.link(eva.email)})
    ana.call("PUT", f"{team}/members/{ana.id}", _ATHLETE, 204)
    assert _owners(ana, team) == ["Rui"]
    rui.call("POST", "/auth/me/delete", {"password": PHRASE}, 204)
    assert _owners(ana, team) == ["Eva"]


def test_the_last_admin_cannot_leave(town: Town) -> None:
    """The team would have nobody to own it."""
    ana, rui, team = _two_admins(town)
    ana.call("PUT", f"{team}/members/{rui.id}", _ATHLETE, 204)
    assert ana.refused("DELETE", f"{team}/members/{ana.id}", status=409) == "last_admin"


def test_only_the_owner_deletes_the_team(town: Town) -> None:
    """With the password, and for everybody."""
    ana, rui, team = _two_admins(town)
    right: Json = {"password": PHRASE}
    assert rui.refused("POST", f"{team}/delete", right) == "owner_only"
    assert ana.refused("POST", f"{team}/delete", {"password": "outra coisa"}) == "wrong_password"
    ana.call("POST", f"{team}/delete", right, 204)
    for person in (ana, rui):
        assert person.refused("GET", team, status=404) == "not_found"
