"""When an envelope is deleted."""

from log import check, read_log
from people import PHRASE
from scene import Scene


def test_an_athlete_revokes(scene: Scene) -> None:
    """The envelope is gone at once, and nobody else can delete it."""
    admin, athlete = scene.admin.person, scene.athlete.person
    ident = scene.athlete.share(scene.race, scene.mine)
    assert admin.refused("DELETE", f"/me/envelopes/{ident}", status=404) == "not_found"
    athlete.call("DELETE", f"/me/envelopes/{ident}", status=204)
    assert scene.state() == "missing"


def test_an_expired_envelope_is_closed_before_it_is_deleted(scene: Scene) -> None:
    """The worker can be late."""
    scene.athlete.share(scene.race, scene.mine, hours=2)
    scene.town.pass_time(hours=3)
    path = f"{scene.team}/envelopes/open"
    assert scene.admin.person.call("POST", path, scene.chosen).content == b"[]"
    scene.town.work()
    assert scene.state() == "missing"


def test_deleting_the_team_ends_every_share(scene: Scene) -> None:
    """The log of the athlete outlives the team, and says who ended it."""
    scene.athlete.share(scene.race, scene.mine)
    admin, athlete = scene.admin.person, scene.athlete.person
    admin.call("POST", f"{scene.team}/delete", {"password": PHRASE}, 204)
    last = check(read_log(athlete))[-1]
    assert (last.action, last.actor_id) == ("revoked", str(admin.id))
