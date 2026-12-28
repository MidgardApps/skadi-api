"""A name and a photo that a member shows to the team, and takes back."""

from pydantic import TypeAdapter

from kit import Town
from people import Json, Person
from photos import CAMERA, LOSSY, jpeg
from skadi.signing import b64
from skadi.teams.consent import Consent
from skadi.teams.profile_routes import ProfileView

_PROFILES = TypeAdapter(list[ProfileView])


def _shown(person: Person, team: str) -> list[ProfileView]:
    """Return what the members show."""
    return _PROFILES.validate_json(person.call("GET", f"{team}/profiles").content)


def _body(name: str, photo: bytes | None = None) -> Json:
    """Accept the text of today."""
    body: Json = {"name": name, "consent_version": 1}
    return {**body, "photo": b64(photo)} if photo else body


def test_nobody_is_shown_without_asking(town: Town) -> None:
    """The list starts empty, and the text comes before the answer."""
    ana, rui = town.person("Ana"), town.person("Rui")
    team = town.team(ana, rui)
    assert _shown(ana, team) == []
    text = rui.get(f"{team}/profiles/consent", Consent)
    assert text.version == 1 and "servidor consegue ler" in text.text
    old: Json = {"name": "Rui Lobo", "consent_version": 0}
    assert rui.refused("PUT", f"{team}/profiles/me", old, 409) == "consent_changed"
    assert _shown(ana, team) == []


def test_a_member_shows_a_name_and_a_photo(town: Town) -> None:
    """The team sees them. A change of the name keeps the photo, and null removes it."""
    ana, rui = town.person("Ana"), town.person("Rui")
    team = town.team(ana, rui)
    path = f"{team}/profiles/{rui.id}/photo"
    rui.call("PUT", f"{team}/profiles/me", _body("Rui Lobo", LOSSY), 204)
    seen = ana.call("GET", path)
    assert (seen.content, seen.headers["content-type"]) == (LOSSY, "image/webp")
    assert seen.headers["cache-control"] == "no-store"
    rui.call("PUT", f"{team}/profiles/me", _body("Rui Serra"), 204)
    assert [(row.name, row.has_photo) for row in _shown(ana, team)] == [("Rui Serra", True)]
    rui.call("PUT", f"{team}/profiles/me", {**_body("Rui Serra"), "photo": None}, 204)
    assert ana.refused("GET", path, status=404) == "not_found"
    rui.call("PUT", f"{team}/profiles/me", _body("Rui Serra", jpeg()), 204)
    assert ana.call("GET", path).headers["content-type"] == "image/jpeg"


def test_a_photo_with_a_camera_in_it_is_refused(town: Town) -> None:
    """Nothing of the request is stored."""
    ana = town.person("Ana")
    team = town.team(ana)
    body = _body("Ana Lobo", CAMERA)
    assert ana.refused("PUT", f"{team}/profiles/me", body, 422) == "invalid_photo"
    # A text whose length no file has.
    cut = {**body, "photo": "AAAAA"}
    assert ana.refused("PUT", f"{team}/profiles/me", cut, 422) == "invalid_photo"
    assert _shown(ana, team) == []
