"""When the key of a section ends, and what becomes of the data that it opened."""

import pytest

from key_scene import KeyScene, with_both_keys
from kit import Town
from merge_kit import notices
from skadi.vault.key_views import KeyView


def test_the_first_key_of_a_section_asks_again(town: Town) -> None:
    """What was sealed to the team does not open with the new key. Nobody is told twice."""
    scene = KeyScene.make(town)
    scene.share(scene.club.of_trail)
    scene.start(scene.club.trail, scene.rui)
    assert (scene.state(), scene.last()) == ("awaiting_approval", "rekeyed")
    assert [str(row.user_id) for row in notices(town, "share_again")] == [str(scene.eva.person.id)]


def test_the_first_key_of_a_section_leaves_the_others_alone(town: Town) -> None:
    """The race of the road section still uses the key of the team."""
    scene = KeyScene.make(town)
    scene.share(scene.club.of_road)
    scene.start(scene.club.trail, scene.rui)
    assert (scene.state(), scene.last()) == ("ready", "shared")
    assert notices(town, "share_again") == []


def test_a_new_key_of_the_team_leaves_the_sections_alone(town: Town) -> None:
    """An envelope of a section stays."""
    scene = with_both_keys(town)
    _, body = scene.ana.key_body(scene.club.team)
    scene.ana.person.post_json(f"{scene.club.team}/key", body, 201)
    assert (scene.state(), scene.last()) == ("ready", "shared")
    assert scene.usable() == (True, True, True)


@pytest.mark.parametrize("way", ["demoted", "removed", "left"])
def test_a_former_section_admin_ends_only_that_key(town: Town, way: str) -> None:
    """The copy that this person may keep opens nothing new."""
    scene = with_both_keys(town)
    club = scene.club
    member = f"{club.trail}/members/{club.rui.id}"
    if way == "demoted":
        club.ana.call("PUT", member, {"role": "athlete"}, 204)
    elif way == "removed":
        club.ana.call("DELETE", member, None, 204)
    else:
        club.rui.call("DELETE", f"{club.team}/members/{club.rui.id}", None, 204)
    assert scene.usable() == (True, False, True)
    assert (scene.state(), scene.last()) == ("awaiting_approval", "rekeyed")
    assert scene.ana.person.get(f"{club.trail}/key", KeyView).own_wrap is None


def test_an_athlete_who_leaves_ends_no_key(town: Town) -> None:
    """Also when the athlete was in the section."""
    scene = with_both_keys(town)
    club = scene.club
    club.eva.call("DELETE", f"{club.trail}/members/{club.eva.id}", None, 204)
    assert scene.usable() == (True, True, True)
    club.eva.call("DELETE", f"{club.team}/members/{club.eva.id}", None, 204)
    assert scene.usable() == (True, True, True)
