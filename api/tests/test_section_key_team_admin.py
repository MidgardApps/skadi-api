"""The keys of sections, when somebody starts or stops being an admin of the team."""

from key_scene import with_both_keys
from kit import Town


def test_an_admin_of_the_team_keeps_the_key_of_a_section(town: Town) -> None:
    """Who leads the section and the team stays a holder after leaving the section."""
    scene = with_both_keys(town)
    club = scene.club
    club.ana.call("PUT", f"{club.team}/members/{club.rui.id}", {"role": "admin"}, 204)
    club.ana.call("DELETE", f"{club.trail}/members/{club.rui.id}", None, 204)
    assert scene.usable() == (True, True, True)


def test_a_former_admin_of_the_team_ends_the_keys_of_the_sections(town: Town) -> None:
    """All but the one that this person still leads."""
    scene = with_both_keys(town)
    club = scene.club
    place = f"{club.team}/members/{club.rui.id}"
    club.ana.call("PUT", place, {"role": "admin"}, 204)
    club.ana.call("PUT", place, {"role": "athlete"}, 204)
    assert scene.usable() == (False, True, False)
    assert scene.state() == "ready"
    club.ana.call("PUT", place, {"role": "admin"}, 204)
    club.rui.call("DELETE", place, None, 204)
    assert scene.usable() == (False, False, False)
    assert (scene.state(), scene.last()) == ("awaiting_approval", "rekeyed")
