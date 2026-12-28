"""Athletes ask for money back, admins open the account and decide."""

import reference as ref
from log import check, read_log
from people import Json
from refund import ACCOUNT, ask, decide, listed, opened, request
from scene import Scene
from season import rows
from skadi.notices.texts import TEXTS


def _kinds(scene: Scene, who: str) -> list[str]:
    """Return the texts that somebody got about refunds."""
    person = scene.admin.person if who == "admin" else scene.athlete.person
    said = person.call("GET", "/me/notices").text
    kinds = [kind for kind in TEXTS if kind.startswith("refund_") and f'"{kind}"' in said]
    return sorted(kinds)


def test_an_admin_opens_the_account_of_a_request(scene: Scene) -> None:
    """The admin hears about it and reads the account, and the log of the athlete says so."""
    refund = ask(scene, 1850)
    assert _kinds(scene, "admin") == ["refund_requested"]
    (row,) = listed(scene.admin.person, f"{scene.team}/refunds?year=2027")
    assert (row.alias, row.amount_cents, row.state) == ("Rui", 1850, "requested")
    assert row.fields == ["holder", "iban"]
    assert opened(scene, refund, scene.key) == ref.canonical({"fields": ACCOUNT})
    lines = check(read_log(scene.athlete.person))
    assert [(line.action, line.fields) for line in lines] == [
        ("shared", ["holder", "iban"]),
        ("opened", ["holder", "iban"]),
    ]
    assert lines[1].actor_id == str(scene.admin.person.id)


def test_a_payment_changes_the_costs_of_the_season(scene: Scene) -> None:
    """The athlete hears about each step, and the team paid the amount of the request."""
    refund = ask(scene, 1850)
    assert decide(scene, refund, "approved").closed_at is None
    paid = decide(scene, refund, "paid")
    assert paid.closed_at == scene.town.world.now
    assert _kinds(scene, "athlete") == ["refund_approved", "refund_paid"]
    enrollment = rows(scene.admin.person, scene.race)["Rui"]
    assert (enrollment.payment, enrollment.team_share_cents) == ("reimbursed", 1850)


def test_a_refusal_has_a_reason_and_allows_another_request(scene: Scene) -> None:
    """The athlete reads why. A state cannot be skipped or repeated."""
    refund = ask(scene)
    admin, path = scene.admin.person, f"{refund}/state"
    assert admin.refused("PUT", path, {"state": "paid"}, 409) == "wrong_order"
    assert admin.refused("PUT", path, {"state": "refused"}, 422) == "reason_missing"
    wrong: Json = {"state": "approved", "reason": "Falta o recibo."}
    assert admin.refused("PUT", path, wrong, 422) == "reason_missing"
    athlete = scene.athlete.person
    assert b"already_asked" in athlete.post_json("/me/refunds", request(scene), 409)
    assert decide(scene, refund, "refused", "Falta o recibo.").reason == "Falta o recibo."
    assert admin.refused("PUT", path, {"state": "approved"}, 409) == "wrong_order"
    athlete.post_json("/me/refunds", request(scene), 201)
    assert [row.state for row in listed(athlete, "/me/refunds")].count("requested") == 1
