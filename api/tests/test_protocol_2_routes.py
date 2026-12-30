"""Keys and documents of protocol 2 on the server, and the change from protocol 1."""

import reference as ref
from devices_2 import NewDevice, newer, upgrade
from people import Json
from scene import Scene
from sealing_2 import read_envelope
from skadi.vault.key_routes import KeyView
from vaults import DETAILS, ENVELOPES


def test_an_envelope_goes_from_an_athlete_to_an_admin(scene: Scene) -> None:
    """The server stores what it cannot read."""
    admin, athlete, _ = upgrade(scene)
    athlete.person.post_json("/me/envelopes", athlete.envelope_both(scene.race, scene.mine), 201)
    raw = admin.person.post_json(f"{scene.team}/envelopes/open", scene.chosen, 200)
    (envelope,) = ENVELOPES.validate_json(raw)
    assert read_envelope(admin.open_key(scene.team), envelope) == ref.padded(DETAILS)


def test_a_team_of_protocol_1_works_until_its_key_is_renewed(scene: Scene) -> None:
    """An admin with a new client does not end what the others use."""
    admin = newer(scene.admin)
    view = admin.save_both()
    assert view.kem_public_key == ref.b64(admin.pair.public()[1])
    scene.athlete.share(scene.race, scene.mine)
    key = admin.person.get(f"{scene.team}/key", KeyView)
    assert (key.kem_public_key, key.usable) == (None, True)
    assert key.admins[0].kem_public_key == view.kem_public_key


def test_an_admin_with_an_old_vault_waits(scene: Scene) -> None:
    """The browser cannot seal to a key that is not there."""
    ana, eva = scene.admin, NewDevice(scene.town, scene.town.person("Eva"))
    invited: Json = {"email": eva.person.email, "role": "admin"}
    ana.person.call("POST", f"{scene.team}/invitations", invited, 201)
    token = scene.town.link(eva.person.email)
    eva.person.call("POST", "/invitations/accept", {"token": token})
    eva.save_vault()
    admin, _, key = upgrade(scene)
    path = f"{scene.team}/key/2/wraps"
    copy = admin.wrap_both(scene.team, 2, key, eva)
    assert b"vault_too_old" in admin.person.post_json(path, copy, 409)
    eva.save_both()
    admin.person.post_json(path, copy, 204)
    assert eva.open_key(scene.team).public() == key.public()
