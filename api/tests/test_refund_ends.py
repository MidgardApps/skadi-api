"""What stays of a refund when somebody leaves, a team ends, or the calendar joins races."""

from calendar_kit import make_facts
from log import check, read_log
from merge_kit import id_of, source_of
from people import PHRASE
from refund import ask, decide, listed, opened
from scene import Scene
from season import choose


def test_leaving_the_team_ends_open_requests_and_keeps_closed_ones(scene: Scene) -> None:
    """The team keeps the amount that it paid, and never the account number."""
    refund = ask(scene)
    decide(scene, refund, "approved")
    decide(scene, refund, "paid")
    athlete, admin = scene.athlete.person, scene.admin.person
    athlete.call("DELETE", f"{scene.team}/members/{athlete.id}", status=204)
    (row,) = listed(admin, f"{scene.team}/refunds?year=2027")
    assert (row.state, row.fields) == ("paid", [])
    assert listed(admin, f"{scene.team}/refunds?year=2026") == []


def test_leaving_the_team_deletes_an_open_request(scene: Scene) -> None:
    """Nobody is asked to pay somebody who left."""
    ask(scene)
    athlete = scene.athlete.person
    athlete.call("DELETE", f"{scene.team}/members/{athlete.id}", status=204)
    assert listed(scene.admin.person, f"{scene.team}/refunds?year=2027") == []
    assert check(read_log(athlete))[-1].action == "revoked"


def test_deleting_the_team_ends_the_document(scene: Scene) -> None:
    """The log of the athlete outlives the team."""
    ask(scene)
    scene.admin.person.call("POST", f"{scene.team}/delete", {"password": PHRASE}, 204)
    assert check(read_log(scene.athlete.person))[-1].action == "revoked"


def test_a_request_follows_a_race_that_the_calendar_joined(scene: Scene) -> None:
    """The document stays readable, because its context does not name the race."""
    refund = ask(scene)
    old = source_of(scene.town, id_of(scene.race))
    new = choose(scene.town, scene.admin.person, scene.team, make_facts("Trail da Serra Nova"))
    kept, now = source_of(scene.town, id_of(new)), scene.town.world.now
    scene.town.world.calendar.merge(old, kept, now)
    scene.town.sync()
    (row,) = listed(scene.athlete.person, "/me/refunds")
    assert row.race_name == "Trail da Serra Nova"
    assert opened(scene, refund, scene.key).startswith(b'{"fields"')
