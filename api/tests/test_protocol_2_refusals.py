"""What the server refuses, so that nobody can weaken a team of protocol 2."""

import reference as ref
import refund
from devices_2 import newer, upgrade
from scene import Scene
from skadi.vault.key_routes import KeyView
from vaults import new_key


def test_a_document_has_the_protocol_of_the_key(scene: Scene) -> None:
    """An old page is asked to load again, so nothing is sealed with one secret only."""
    path = "/me/envelopes"
    athlete = newer(scene.athlete)
    old = scene.athlete.envelope(scene.race, scene.mine)
    upgrade(scene)
    late = scene.athlete.envelope(scene.race, scene.mine)
    assert b"key_changed" in athlete.person.post_json(path, old, 409)
    assert b"old_protocol" in athlete.person.post_json(path, late, 409)
    refund.accept(scene)
    body = refund.request(scene)
    assert b"old_protocol" in athlete.person.post_json("/me/refunds", body, 409)


def test_a_new_document_needs_a_new_key(scene: Scene) -> None:
    """Admins of protocol 1 could not open it."""
    admin, athlete, _ = upgrade(scene)
    body = athlete.envelope_both(scene.race, scene.mine)
    # The key of the team before, as another version that has only one secret.
    with scene.town.app.sessions() as db:
        db.connection().exec_driver_sql("update team_keys set kem_public_key = null")
        db.commit()
    assert b"old_protocol" in athlete.person.post_json("/me/envelopes", body, 409)
    assert admin.person.get(f"{scene.team}/key", KeyView).kem_public_key is None


def test_a_team_never_goes_back(scene: Scene) -> None:
    """Otherwise a stolen session could weaken every later envelope."""
    admin, _, _ = upgrade(scene)
    version, key = 3, new_key()
    body = {
        "version": version,
        "public_key": ref.b64(ref.public_bytes(key)),
        "wraps": [scene.admin.wrap(scene.team, version, key, scene.admin)],
    }
    assert b"old_protocol" in admin.person.post_json(f"{scene.team}/key", body, 409)
    assert admin.person.get(f"{scene.team}/key", KeyView).version == 2


def test_a_copy_with_one_secret_is_refused(scene: Scene) -> None:
    """It would open the whole key for whoever breaks that one."""
    admin = newer(scene.admin)
    admin.save_both()
    key, body = admin.key_body(scene.team)
    weak = scene.admin.wrap(scene.team, 2, key.curve, scene.admin)
    path = f"{scene.team}/key"
    assert b"old_protocol" in admin.person.post_json(path, {**body, "wraps": [weak]}, 409)
    alone = {name: value for name, value in body.items() if name != "kem_public_key"}
    assert b"old_protocol" in admin.person.post_json(path, alone, 409)
    assert admin.person.get(path, KeyView).version == 1
