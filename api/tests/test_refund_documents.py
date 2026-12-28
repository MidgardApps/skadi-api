"""When the sealed document of a refund ends, and what stays."""

from datetime import timedelta
from uuid import UUID

import pytest
from sqlalchemy import update
from sqlalchemy.orm import Session

from log import check, read_log
from refund import ask, decide, document, listed, opened, request
from scene import Scene
from skadi.refunds import keep
from skadi.refunds.models import RefundDocument
from skadi.vault.audit import lock_athlete


def _fields(scene: Scene) -> list[list[str]]:
    """Return what the documents of the athlete hold."""
    return [row.fields for row in listed(scene.athlete.person, "/me/refunds")]


def test_the_document_goes_a_month_after_the_payment(scene: Scene) -> None:
    """The amount stays for the accounts of the team."""
    refund = ask(scene)
    decide(scene, refund, "approved")
    paid = decide(scene, refund, "paid")
    assert paid.document_until == scene.town.world.now + timedelta(days=30)
    scene.town.pass_time(days=31)
    scene.admin.person.sign_in()
    assert scene.admin.person.refused("POST", f"{refund}/open", status=409) == "no_document"
    scene.town.work()
    scene.athlete.person.sign_in()
    assert _fields(scene) == [[]]
    assert check(read_log(scene.athlete.person))[-1].action == "expired"
    assert "refund_again" not in scene.athlete.person.call("GET", "/me/notices").text


def test_a_forgotten_request_does_not_keep_the_document(scene: Scene) -> None:
    """After half a year the athlete has to send it again."""
    ask(scene)
    scene.town.pass_time(days=181)
    scene.town.work()
    scene.athlete.person.sign_in()
    assert _fields(scene) == [[]]
    assert "refund_again" in scene.athlete.person.call("GET", "/me/notices").text


def test_a_new_team_key_asks_for_the_document_again(scene: Scene) -> None:
    """The old document cannot be opened any more, so it is deleted."""
    refund = ask(scene)
    old = request(scene)["document"]
    key = scene.admin.start_key(scene.team)
    athlete, ident = scene.athlete.person, refund.rpartition("/")[2]
    assert _fields(scene) == [[]]
    assert "refund_again" in athlete.call("GET", "/me/notices").text
    assert check(read_log(athlete))[-1].action == "rekeyed"
    path = f"/me/refunds/{ident}/document"
    assert b"key_changed" in athlete.put_json(path, old, 409)
    athlete.put_json(path, document(scene, ident, 1850), 200)
    assert opened(scene, refund, key).startswith(b'{"fields"')


def test_a_document_that_arrives_during_the_cleaning_stays(
    scene: Scene, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The athlete sends it again between the search and the lock."""
    ask(scene)
    scene.town.pass_time(days=181)
    real = lock_athlete

    def sent_again(db: Session, athlete_id: UUID) -> None:
        """Store a new date from another connection, and then lock."""
        with scene.town.app.sessions() as other:
            other.execute(
                update(RefundDocument).values(delete_at=scene.town.app.now() + timedelta(days=180))
            )
            other.commit()
        real(db, athlete_id)

    monkeypatch.setattr(keep, "lock_athlete", sent_again)
    with scene.town.app.sessions() as db:
        keep.expire_documents(scene.town.app, db)
        db.commit()
    scene.athlete.person.sign_in()
    assert _fields(scene) == [["holder", "iban"]]
