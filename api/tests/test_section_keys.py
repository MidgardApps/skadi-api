"""The key of a section: who makes it, who gets it, and what it opens."""

import reference as ref
from key_scene import KeyScene, chosen, opened
from kit import Town
from sealing_2 import read_envelope
from skadi.season.views import SeasonRace
from skadi.vault.key_views import KeyView
from vaults import DETAILS, SHARED


def test_a_section_admin_opens_what_is_sealed_to_the_section(town: Town) -> None:
    """The envelope names the section, and the log names who opened it."""
    scene = KeyScene.make(town)
    trail, team = scene.club.trail, scene.club.team
    key = scene.start(trail, scene.rui, scene.ana)
    mine = scene.share(scene.club.of_trail, trail)
    (envelope,) = opened(scene.rui.person, team, mine)
    assert str(envelope.section_id) == trail.rpartition("/")[2]
    assert read_envelope(key, envelope) == ref.padded(DETAILS)
    assert scene.last() == "opened"
    # An admin of the team has a copy too.
    assert scene.ana.open_section_key(trail).public() == key.public()
    (envelope,) = opened(scene.ana.person, team, mine)
    assert read_envelope(scene.ana.open_section_key(trail), envelope) == ref.padded(DETAILS)
    scene.rui.person.post_json(f"{team}/envelopes/exported", chosen(mine), 204)
    assert scene.last() == "exported"


def test_everybody_sees_who_can_open_the_data(town: Town) -> None:
    """Only the admins of the section and of the team see more than the names."""
    scene = KeyScene.make(town)
    trail, team = scene.club.trail, scene.club.team
    before = scene.eva.person.get(f"{trail}/key", KeyView)
    assert (before.version, before.usable, before.public_key) == (0, False, None)
    scene.start(trail, scene.rui)
    seen = scene.eva.person.get(f"{trail}/key", KeyView)
    assert [row.alias for row in seen.holders] == ["Ana", "Rui"]
    assert (seen.version, seen.usable, seen.admins, seen.own_wrap) == (1, True, [], None)
    assert [row.alias for row in scene.eva.person.get(f"{team}/key", KeyView).holders] == ["Ana"]
    of_road = scene.ze.person.get(f"{trail}/key", KeyView)
    assert of_road.admins == []
    own = scene.rui.person.get(f"{trail}/key", KeyView)
    assert {row.alias: row.has_key for row in own.admins} == {"Ana": False, "Rui": True}
    team_key = scene.rui.person.get(f"{team}/key", KeyView)
    assert team_key.admins == []


def test_a_race_says_whose_key_to_use(town: Town) -> None:
    """The other section still uses the key of the team."""
    scene = KeyScene.make(town)
    club = scene.club
    scene.start(club.trail, scene.rui)
    trail = club.ana.get(f"{club.race}?entry_id={club.of_trail}", SeasonRace)
    road = club.ana.get(f"{club.race}?entry_id={club.of_road}", SeasonRace)
    assert str(trail.key_section_id) == club.trail.rpartition("/")[2]
    assert road.key_section_id is None
    scene.share(club.of_road)
    (shared,) = SHARED.validate_json(scene.eva.person.call("GET", "/me/envelopes").content)
    assert shared.section_id is None


def test_a_holder_passes_the_key_on(town: Town) -> None:
    """Somebody without the key cannot, and an athlete never gets it."""
    scene = KeyScene.make(town)
    trail = scene.club.trail
    key = scene.start(trail, scene.rui)
    path = f"{trail}/key/1/wraps"
    for_ana = scene.ana.wrap_section(trail, 1, key, scene.ana)
    assert b'"no_key"' in scene.ana.person.post_json(path, for_ana, 403)
    for_eva = scene.rui.wrap_section(trail, 1, key, scene.eva)
    assert b'"not_an_admin"' in scene.rui.person.post_json(path, for_eva, 422)
    for_ze = scene.rui.wrap_section(trail, 1, key, scene.ze)
    assert b'"not_an_admin"' in scene.rui.person.post_json(path, for_ze, 422)
    scene.rui.person.post_json(path, scene.rui.wrap_section(trail, 1, key, scene.ana), 204)
    assert scene.ana.open_section_key(trail).public() == key.public()
    stale = f"{trail}/key/2/wraps"
    assert b'"key_changed"' in scene.rui.person.post_json(stale, for_ana, 409)


def test_a_key_needs_the_next_number_and_a_copy_for_its_maker(town: Town) -> None:
    """Two admins cannot make the same version, and nobody makes a key that they cannot open."""
    scene = KeyScene.make(town)
    trail, road = scene.club.trail, scene.club.road
    _, body = scene.rui.section_body(trail)
    scene.start(trail, scene.ana)
    assert b'"key_changed"' in scene.rui.person.post_json(f"{trail}/key", body, 409)
    _, other = scene.ana.section_body(trail)
    assert b'"own_copy_missing"' in scene.rui.person.post_json(f"{trail}/key", other, 422)
    # The rights end at the own section.
    _, theirs = scene.rui.section_body(road)
    assert b'"admin_only"' in scene.rui.person.post_json(f"{road}/key", theirs, 403)


def test_a_key_of_a_section_always_has_two_halves(town: Town) -> None:
    """There is no key of protocol 1, and no copy that only one secret protects."""
    scene = KeyScene.make(town)
    trail = scene.club.trail
    _, body = scene.rui.section_body(trail)
    point = {name: value for name, value in body.items() if name != "kem_public_key"}
    scene.rui.person.post_json(f"{trail}/key", point, 422)
    sealed = scene.rui.wrap(scene.club.team, 1, scene.rui.key, scene.rui)
    old = {**body, "wraps": [sealed]}
    assert b'"old_protocol"' in scene.rui.person.post_json(f"{trail}/key", old, 409)
