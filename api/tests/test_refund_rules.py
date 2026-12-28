"""Who can ask for money back, and when."""

import pytest

from log import check, read_log
from refund import accept, ask, decide, document, listed, request
from scene import Scene


def test_only_admins_of_the_team_read_and_decide(scene: Scene) -> None:
    """The athlete sees the own request without the sealed document."""
    refund = ask(scene)
    athlete, stranger = scene.athlete.person, scene.town.person("Eva")
    for method, path in (
        ("GET", f"{scene.team}/refunds?year=2027"),
        ("POST", f"{refund}/open"),
        ("PUT", f"{refund}/state"),
    ):
        assert athlete.refused(method, path, {"state": "approved"}) == "admin_only"
    assert "sealed" not in athlete.call("GET", "/me/refunds").text
    assert b"not_found" in stranger.post_json("/me/refunds", request(scene), 404)
    wrong = request(scene, athlete_id=str(stranger.id))
    assert b"not_found" in athlete.post_json("/me/refunds", wrong, 404)


def test_an_outsider_reaches_no_request(scene: Scene) -> None:
    """Neither as its athlete, nor in its team, nor through a team of their own."""
    refund = ask(scene)
    ident, stranger = refund.rpartition("/")[2], scene.town.person("Eva")
    other = scene.town.team(stranger)
    own = f"/me/refunds/{ident}"
    assert stranger.refused("DELETE", own, status=404) == "not_found"
    sealed = document(scene, ident, 1850)
    assert b"not_found" in stranger.put_json(f"{own}/document", sealed, 404)
    for path in (refund, f"{other}/refunds/{ident}"):
        assert stranger.refused("POST", f"{path}/open", status=404) == "not_found"
        assert stranger.refused("PUT", f"{path}/state", {"state": "paid"}, 404) == "not_found"
    kept = listed(scene.athlete.person, "/me/refunds")[0]
    assert (kept.state, kept.fields) == ("requested", ["holder", "iban"])


def test_there_has_to_be_something_to_pay(scene: Scene) -> None:
    """The team did not approve yet, or it has paid already."""
    athlete = scene.athlete.person
    assert b"nothing_to_refund" in athlete.post_json("/me/refunds", request(scene), 409)
    accept(scene)
    path = f"{scene.team}/enrollments/{scene.mine.id}"
    scene.admin.person.call("PATCH", path, {"payment": "paid_by_team"})
    assert b"nothing_to_refund" in athlete.post_json("/me/refunds", request(scene), 409)


@pytest.mark.parametrize("state", ["requested", "approved"])
def test_an_athlete_takes_an_open_request_back(scene: Scene, state: str) -> None:
    """Nothing stays, and the log says that the share ended."""
    refund = ask(scene)
    if state == "approved":
        decide(scene, refund, state)
    athlete, ident = scene.athlete.person, refund.rpartition("/")[2]
    athlete.call("DELETE", f"/me/refunds/{ident}", status=204)
    assert listed(athlete, "/me/refunds") == []
    assert check(read_log(athlete))[-1].action == "revoked"


def test_a_closed_request_does_not_change(scene: Scene) -> None:
    """The team keeps what it paid."""
    refund = ask(scene)
    decide(scene, refund, "approved")
    decide(scene, refund, "paid")
    ident = refund.rpartition("/")[2]
    path = f"/me/refunds/{ident}"
    assert scene.athlete.person.refused("DELETE", path, status=409) == "refund_closed"
