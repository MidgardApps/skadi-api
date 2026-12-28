"""A shown name and photo are deleted."""

import base64

from pydantic import TypeAdapter

from kit import Town
from people import Json, Person
from photos import LOSSY
from skadi.teams.profile_routes import ProfileView

_PROFILES = TypeAdapter(list[ProfileView])


def _shown(person: Person, team: str) -> list[ProfileView]:
    """Return what the members show."""
    return _PROFILES.validate_json(person.call("GET", f"{team}/profiles").content)


def _body(name: str, photo: bytes | None = None) -> Json:
    """Accept the text of today."""
    body: Json = {"name": name, "consent_version": 1}
    return {**body, "photo": base64.b64encode(photo).decode()} if photo else body


def test_taking_it_back_deletes_both(town: Town) -> None:
    """At any time, and also when there is nothing."""
    ana, rui = town.person("Ana"), town.person("Rui")
    team = town.team(ana, rui)
    rui.call("PUT", f"{team}/profiles/me", _body("Rui Lobo", LOSSY), 204)
    for _ in range(2):
        rui.call("DELETE", f"{team}/profiles/me", status=204)
    assert _shown(ana, team) == []
    assert ana.refused("GET", f"{team}/profiles/{rui.id}/photo", status=404) == "not_found"


def test_leaving_the_team_deletes_both(town: Town) -> None:
    """Coming back starts without them."""
    ana, rui = town.person("Ana"), town.person("Rui")
    team = town.team(ana, rui)
    rui.call("PUT", f"{team}/profiles/me", _body("Rui Lobo", LOSSY), 204)
    ana.call("DELETE", f"{team}/members/{rui.id}", status=204)
    assert _shown(ana, team) == []
    ana.call("POST", f"{team}/invitations", {"email": rui.email}, 201)
    rui.call("POST", "/invitations/accept", {"token": town.link(rui.email)})
    assert _shown(ana, team) == []


def test_each_team_is_asked_on_its_own(town: Town) -> None:
    """Showing a name to one team says nothing to another one."""
    ana, rui = town.person("Ana"), town.person("Rui")
    first, second = town.team(ana, rui), town.team(ana, rui)
    rui.call("PUT", f"{first}/profiles/me", _body("Rui Lobo", LOSSY), 204)
    assert _shown(ana, second) == []
    assert ana.refused("GET", f"{second}/profiles/{rui.id}/photo", status=404) == "not_found"
