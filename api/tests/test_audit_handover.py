"""The audit key changes, and the old key vouches for the new one."""

import pytest
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec, utils
from pydantic import SecretStr

import reference as ref
from log import check, read_log
from scene import Scene
from skadi.config import Settings, validate_settings
from skadi.vault.audit_routes import AuditPage

FIRST, SECOND, THIRD = ("a" * 32, "b" * 32, "c" * 32)


def _change(scene: Scene, patch: pytest.MonkeyPatch, old: str, new: str) -> None:
    """Start the service again with another secret."""
    patch.setattr(scene.town.app.settings, "audit_secret", SecretStr(new))
    patch.setattr(scene.town.app.settings, "audit_secret_previous", SecretStr(old))


def _signed_by(public: str, page: AuditPage, at: int) -> bool:
    """Tell whether a key signed an entry."""
    raw = ref.unb64(page.items[at].signature)
    der = utils.encode_dss_signature(int.from_bytes(raw[:32]), int.from_bytes(raw[32:]))
    key = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), ref.unb64(public))
    try:
        key.verify(der, bytes.fromhex(page.items[at].hash), ec.ECDSA(hashes.SHA256()))
    except InvalidSignature:
        return False
    return True


def _follow(page: AuditPage, trusted: str) -> str:
    """Accept every handover like a client, and return the key that it ends with."""
    for change in page.handovers:
        assert change.old_public_key == trusted
        new, proof = ref.unb64(change.public_key), ref.unb64(change.signature)
        assert ref.endorsed(ref.unb64(trusted), change.from_sequence, new, proof)
        trusted = change.public_key
    return trusted


def test_a_new_key_is_signed_by_the_old_one(scene: Scene, monkeypatch: pytest.MonkeyPatch) -> None:
    """A device that knows the old key accepts the new one from the next entry on."""
    athlete = scene.athlete.person
    scene.athlete.share(scene.race, scene.mine)
    before = read_log(athlete)
    assert before.handovers == []
    _change(scene, monkeypatch, FIRST, SECOND)
    scene.admin.person.call("POST", f"{scene.team}/envelopes/open", scene.chosen)
    after = read_log(athlete)
    assert [change.from_sequence for change in after.handovers] == [2]
    assert _follow(after, before.public_key) == after.public_key != before.public_key
    assert _signed_by(before.public_key, after, 0)
    assert _signed_by(after.public_key, after, 1)
    check(read_log(athlete, 1), before.items[0].hash)


def test_the_change_is_told_once(scene: Scene, monkeypatch: pytest.MonkeyPatch) -> None:
    """Without the old secret the handover stays, and reading does not repeat it."""
    athlete = scene.athlete.person
    scene.athlete.share(scene.race, scene.mine)
    first = read_log(athlete).public_key
    _change(scene, monkeypatch, FIRST, SECOND)
    told = read_log(athlete)
    assert read_log(athlete).handovers == told.handovers
    _change(scene, monkeypatch, "", SECOND)
    assert read_log(athlete).handovers == told.handovers
    assert _follow(told, first) == told.public_key


def test_the_worker_hands_every_log_over(scene: Scene, monkeypatch: pytest.MonkeyPatch) -> None:
    """Two changes without an entry between them make a chain of two."""
    town, athlete = scene.town, scene.athlete.person
    scene.athlete.share(scene.race, scene.mine)
    first = read_log(athlete).public_key
    for old, new in ((FIRST, SECOND), (SECOND, THIRD)):
        _change(scene, monkeypatch, old, new)
        town.pass_time(hours=1)
        town.work()
    _change(scene, monkeypatch, "", THIRD)
    page = read_log(athlete)
    assert [change.from_sequence for change in page.handovers] == [2, 2]
    assert _follow(page, first) == page.public_key


def test_a_wrong_old_secret_signs_nothing(scene: Scene, monkeypatch: pytest.MonkeyPatch) -> None:
    """A key that did not sign the last entry cannot vouch for the next one."""
    scene.athlete.share(scene.race, scene.mine)
    _change(scene, monkeypatch, THIRD, SECOND)
    assert read_log(scene.athlete.person).handovers == []


def test_a_log_of_the_new_key_needs_no_handover(
    scene: Scene, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Somebody whose first entry came after the change trusts the new key from the start."""
    _change(scene, monkeypatch, FIRST, SECOND)
    assert read_log(scene.athlete.person).handovers == []
    scene.athlete.share(scene.race, scene.mine)
    page = read_log(scene.athlete.person)
    assert page.handovers == []
    check(page)


def test_a_weak_old_secret_is_refused() -> None:
    """The old secret still protects the entries that it signed."""
    good = SecretStr("s" * 32)
    settings = Settings(
        session_secret=good, audit_secret=good, audit_secret_previous=SecretStr("short")
    )
    with pytest.raises(SystemExit, match="AUDIT_SECRET_PREVIOUS"):
        validate_settings(settings)
