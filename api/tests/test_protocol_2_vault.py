"""What becomes of a copy of the team key when a vault changes."""

import pytest

import reference as ref
from devices_2 import NewDevice, upgrade
from scene import Scene
from skadi.vault.key_routes import KeyView
from vaults import new_key


@pytest.mark.parametrize("change", ["same", "old client", "new curve", "new lattice"])
def test_when_a_copy_of_the_team_key_is_lost(scene: Scene, change: str) -> None:
    """Only when a key of the vault is another one. An old client takes nothing away."""
    admin, _, _ = upgrade(scene)
    stored = ref.b64(admin.pair.public()[1])
    if change == "new curve":
        admin.key = new_key()
    if change == "new lattice":
        admin.lattice = NewDevice(scene.town, admin.person).lattice
    view = admin.save_vault() if change == "old client" else admin.save_both()
    has_copy = admin.person.get(f"{scene.team}/key", KeyView).own_wrap is not None
    assert has_copy is (change in {"same", "old client"})
    assert (view.kem_public_key == stored) is (change != "new lattice")


def test_a_new_vault_of_an_old_client_has_one_key(scene: Scene) -> None:
    """The key of protocol 2 belongs to the vault before."""
    admin, _, _ = upgrade(scene)
    admin.key = new_key()
    assert admin.save_vault().kem_public_key is None
