"""The address of a member, which the admins see only by choice."""

from pydantic import TypeAdapter

from kit import Town
from people import Json, Person
from skadi.teams.address_routes import AddressView
from skadi.teams.member_routes import MemberView

_MEMBERS = TypeAdapter(list[MemberView])


def _addresses(person: Person, team: str) -> dict[str, str | None]:
    """Return the addresses that somebody sees."""
    rows = _MEMBERS.validate_json(person.call("GET", f"{team}/members").content)
    return {row.alias: row.email for row in rows}


def test_an_admin_sees_an_address_only_after_the_member_agrees(town: Town) -> None:
    """Taking it back hides it at once, and another athlete never sees it."""
    ana, rui, eva = (town.person(name) for name in ("Ana", "Rui", "Eva"))
    team = town.team(ana, rui, eva)
    path = f"{team}/profiles/me/address"
    assert "example.org" not in ana.call("GET", f"{team}/members").text
    rui.call("PUT", path, {"consent_version": 1}, 204)
    assert _addresses(ana, team) == {"Ana": None, "Eva": None, "Rui": rui.email}
    assert _addresses(eva, team) == {"Ana": None, "Eva": None, "Rui": None}
    rui.call("DELETE", path, status=204)
    assert _addresses(ana, team)["Rui"] is None


def test_a_member_reads_the_text_and_the_own_choice(town: Town) -> None:
    """The choice starts as no, and the number of the text is the one to send back."""
    rui = town.person("Rui")
    path = f"{town.team(town.person('Ana'), rui)}/profiles/me/address"
    before = rui.get(path, AddressView)
    assert not before.shown and "e-mail" in before.consent.text
    rui.call("PUT", path, {"consent_version": before.consent.version}, 204)
    assert rui.get(path, AddressView).shown
    rui.call("DELETE", path, status=204)
    assert not rui.get(path, AddressView).shown


def test_the_choice_is_about_one_team_and_one_text(town: Town) -> None:
    """Another team learns nothing, and an old text is refused."""
    ana, rui, eva = (town.person(name) for name in ("Ana", "Rui", "Eva"))
    first, second = town.team(ana, rui), town.team(eva, rui)
    rui.call("PUT", f"{first}/profiles/me/address", {"consent_version": 1}, 204)
    assert _addresses(eva, second)["Rui"] is None
    old: Json = {"consent_version": 0}
    path = f"{second}/profiles/me/address"
    assert rui.refused("PUT", path, old, 409) == "consent_changed"
    assert ana.refused("GET", path, status=404) == "not_found"


def test_leaving_the_team_ends_the_consent(town: Town) -> None:
    """Whoever comes back is asked again."""
    ana, rui = town.person("Ana"), town.person("Rui")
    team = town.team(ana, rui)
    path = f"{team}/profiles/me/address"
    rui.call("PUT", path, {"consent_version": 1}, 204)
    rui.call("DELETE", f"{team}/members/{rui.id}", status=204)
    ana.call("POST", f"{team}/invitations", {"email": rui.email}, 201)
    rui.call("POST", "/invitations/accept", {"token": town.link(rui.email)})
    assert not rui.get(path, AddressView).shown
