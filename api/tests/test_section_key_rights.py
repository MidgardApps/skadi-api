"""Which envelopes a server takes, and which ones it gives to whom, when sections have keys."""

from key_scene import KeyScene, chosen
from kit import Town
from log import check, read_log
from people import Json
from two_sections import go
from vaults import QUESTIONS


def test_an_envelope_for_the_other_key_is_refused(town: Town) -> None:
    """A page from before sections had keys seals to the team and has to be loaded again."""
    scene = KeyScene.make(town)
    club, eva = scene.club, scene.eva
    scene.start(club.trail, scene.rui)
    mine = go(eva.person, club.race, club.of_trail)
    for_team = eva.envelope_both(club.race, mine)
    assert b'"old_protocol"' in eva.person.post_json("/me/envelopes", for_team, 409)
    scene.start(club.road, scene.ze)
    for_road = eva.envelope_both(club.race, mine, club.road)
    assert b'"key_changed"' in eva.person.post_json("/me/envelopes", for_road, 409)
    old = eva.envelope_both(club.race, mine, club.trail)
    scene.start(club.trail, scene.rui)
    assert b'"key_changed"' in eva.person.post_json("/me/envelopes", old, 409)


def test_a_section_without_a_key_takes_only_the_one_of_the_team(town: Town) -> None:
    """Whoever names a section without a key does not get past the check of the version."""
    scene = KeyScene.make(town)
    club, eva = scene.club, scene.eva
    mine = go(eva.person, club.race, club.of_trail)
    document = {**eva.envelope_both(club.race, mine), "section_id": club.trail.rpartition("/")[2]}
    assert b'"key_changed"' in eva.person.post_json("/me/envelopes", document, 409)


def test_without_a_key_of_the_section_its_admin_opens_nothing(town: Town) -> None:
    """As before: only the admins of the team."""
    scene = KeyScene.make(town)
    club = scene.club
    mine = scene.share(club.of_trail)
    before = len(check(read_log(scene.eva.person)))
    for action, more in (("open", {}), ("exported", {}), ("ask", {"fields": ["full_name"]})):
        body: Json = {**chosen(mine), **more}
        refusal = scene.rui.person.post_json(f"{club.team}/envelopes/{action}", body, 403)
        assert b'"admin_only"' in refusal
    assert len(check(read_log(scene.eva.person))) == before


def test_one_enrollment_of_another_section_refuses_the_whole_request(town: Town) -> None:
    """Nothing is written to a log before the refusal."""
    scene = KeyScene.make(town)
    club, team = scene.club, scene.club.team
    scene.start(club.trail, scene.rui)
    scene.start(club.road, scene.ze)
    own = scene.share(club.of_trail, club.trail)
    other = go(scene.ze.person, club.race, club.of_road)
    before = len(check(read_log(scene.eva.person)))
    question: Json = {**chosen(own, other), "fields": ["full_name"]}
    for action, body in (
        ("ask", question),
        ("open", chosen(own, other)),
        ("exported", chosen(own, other)),
    ):
        scene.rui.person.post_json(f"{team}/envelopes/{action}", body, 403)
        scene.ze.person.post_json(f"{team}/envelopes/{action}", body, 403)
    assert len(check(read_log(scene.eva.person))) == before


def test_a_section_admin_asks_and_the_question_names_the_key(town: Town) -> None:
    """The athlete knows whose key the answer needs."""
    scene = KeyScene.make(town)
    club, eva = scene.club, scene.eva
    mine = go(eva.person, club.race, club.of_trail)
    question: Json = {**chosen(mine), "fields": ["full_name"]}
    scene.ana.person.post_json(f"{club.team}/envelopes/ask", question, 204)
    asked = QUESTIONS.validate_json(eva.person.call("GET", "/me/questions").content)
    assert [row.key_section_id for row in asked] == [None]
    scene.start(club.trail, scene.rui)
    scene.rui.person.post_json(f"{club.team}/envelopes/ask", question, 204)
    asked = QUESTIONS.validate_json(eva.person.call("GET", "/me/questions").content)
    assert [str(row.key_section_id) for row in asked] == [club.trail.rpartition("/")[2]]
