"""Races that change the section, and with it the key that opens their data."""

from key_scene import with_both_keys
from kit import Town
from merge_kit import notices
from skadi.vault.key_views import KeyView
from two_sections import go


def test_a_removed_key_gives_the_races_back_to_the_team(town: Town) -> None:
    """The number goes on, so nothing old passes for the next key."""
    scene = with_both_keys(town)
    club = scene.club
    club.ana.call("DELETE", f"{club.trail}/key", None, 204)
    seen = scene.ana.person.get(f"{club.trail}/key", KeyView)
    assert (seen.version, seen.usable, seen.public_key, seen.own_wrap) == (1, False, None, None)
    assert (scene.state(), scene.last()) == ("awaiting_approval", "rekeyed")
    assert len(notices(town, "share_again")) == 1
    scene.share(club.of_trail)
    assert scene.state() == "ready"
    scene.start(club.trail, scene.rui)
    assert scene.rui.person.get(f"{club.trail}/key", KeyView).version == 2
    assert scene.usable() == (True, True, True)


def test_a_race_that_changes_section_is_asked_for_again(town: Town) -> None:
    """Going to the whole team, and with nobody who can open it, nobody is told yet."""
    scene = with_both_keys(town)
    club = scene.club
    club.ana.call("DELETE", f"{club.race}?entry_id={club.of_road}", None, 204)
    club.ana.call("PUT", club.race, {"section_id": club.road.rpartition("/")[2]}, 200)
    assert (scene.state(), scene.last()) == ("awaiting_approval", "rekeyed")
    assert len(notices(town, "share_again")) == 1


def test_a_section_that_goes_away_takes_its_key_along(town: Town) -> None:
    """The race belongs to the whole team, and so does the question."""
    scene = with_both_keys(town)
    club = scene.club
    go(club.ze, club.race, club.of_road)
    club.ana.call("DELETE", club.trail, None, 204)
    assert (scene.state(), scene.last()) == ("awaiting_approval", "rekeyed")
    club.ana.refused("GET", f"{club.trail}/key", None, 404)


def test_nobody_is_told_while_there_is_no_key(town: Town) -> None:
    """The next key of the section tells them."""
    scene = with_both_keys(town)
    club = scene.club
    club.ana.call("DELETE", f"{club.race}?entry_id={club.of_road}", None, 204)
    club.ana.call("PUT", f"{club.road}/members/{club.ze.id}", {"role": "athlete"}, 204)
    club.ana.call("PUT", club.race, {"section_id": club.road.rpartition("/")[2]}, 200)
    assert scene.last() == "rekeyed"
    assert notices(town, "share_again") == []
    scene.start(club.road, scene.ana)
    assert len(notices(town, "share_again")) == 1


def test_a_vault_that_starts_again_loses_its_copies(town: Town) -> None:
    """The key stays for the others."""
    scene = with_both_keys(town)
    club = scene.club
    scene.rui.person.call("DELETE", "/me/vault", None, 204)
    seen = scene.ana.person.get(f"{club.trail}/key", KeyView)
    assert {row.alias: row.has_key for row in seen.admins} == {"Ana": True, "Rui": False}
    assert seen.usable is True
