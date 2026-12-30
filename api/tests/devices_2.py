"""What a client of protocol 2 does with keys. Only tests can decrypt."""

from dataclasses import dataclass, field
from datetime import timedelta
from uuid import uuid4

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec, mlkem

import reference as ref
from people import Json
from scene import Scene
from sealing_2 import bound_of, new_pair, public_of, read, seal
from skadi.season.views import EnrollmentView
from skadi.vault.documents import Sealed
from skadi.vault.key_views import KeyView
from skadi.vault.own_routes import VaultView
from vaults import DETAILS, Device, moment


@dataclass
class NewDevice(Device):
    """A device whose client knows protocol 2."""

    lattice: mlkem.MLKEM768PrivateKey = field(default_factory=mlkem.MLKEM768PrivateKey.generate)

    @property
    def pair(self) -> ref.Hybrid:
        """Both keys of the vault."""
        return ref.Hybrid(self.key, self.lattice)

    def save_both(self) -> VaultView:
        """Send the state of the vault with both public keys."""
        body: Json = {
            "based_on": self.revision,
            "revision": self.revision + 1,
            "public_key": ref.b64(self.pair.public()[0]),
            "kem_public_key": ref.b64(self.pair.public()[1]),
            "checksum": ref.b64(ref.checksum(b"salt", DETAILS)),
            "filled_fields": ["tax_number", "full_name"],
        }
        self.revision += 1
        return self.person.send("PUT", "/me/vault", body, VaultView)

    def wrap_both(
        self, team: str, version: int, key: ref.Hybrid, admin: "NewDevice"
    ) -> dict[str, object]:
        """Seal the seed and the private key of the team to an admin."""
        bound = ref.context("skadi/team-key/2", team[7:], version, str(admin.person.id))
        plaintext = key.lattice.private_bytes_raw() + ref.pkcs8(key.curve)
        return {
            "user_id": str(admin.person.id),
            "sealed": seal(admin.pair.public(), plaintext, bound),
        }

    def key_body(self, team: str, *others: "NewDevice") -> tuple[ref.Hybrid, dict[str, object]]:
        """Write the next team key of protocol 2."""
        version, key = self.person.get(f"{team}/key", KeyView).version + 1, new_pair()
        point, lattice = key.public()
        wraps = [self.wrap_both(team, version, key, admin) for admin in (self, *others)]
        body = {"version": version, "public_key": ref.b64(point), "wraps": wraps}
        return key, {**body, "kem_public_key": ref.b64(lattice)}

    def open_key(self, team: str) -> ref.Hybrid:
        """Open the own copy of the team key."""
        view = self.person.get(f"{team}/key", KeyView)
        assert view.own_wrap is not None
        bound = ref.context("skadi/team-key/2", team[7:], view.version, str(self.person.id))
        return self.opened(view.own_wrap, bound)

    def opened(self, copy: Sealed, bound: bytes) -> ref.Hybrid:
        """Read both private keys out of a copy."""
        raw = ref.unseal_twice(self.pair, read(copy), bound)
        curve = serialization.load_der_private_key(raw[64:], None)
        assert isinstance(curve, ec.EllipticCurvePrivateKey)
        return ref.Hybrid(curve, ref.lattice_key(raw[:64]))

    def envelope_both(
        self, race: str, mine: EnrollmentView, place: str | None = None
    ) -> dict[str, object]:
        """Encrypt the details for one race with protocol 2, for the team or for a section."""
        team, _, race_id = race.partition("/season/")
        view = self.person.get(f"{place or team}/key", KeyView)
        until = moment(self.town.world.now + timedelta(hours=48))
        document: dict[str, object] = {
            "id": str(uuid4()),
            "team_id": team[7:],
            "team_key_version": view.version,
            "race_id": race_id,
            "distance_id": str(mine.distance_id or race_id),
            "athlete_id": str(self.person.id),
            "fields": sorted(DETAILS),
            "expires_at": until,
        }
        if place is not None:
            document["section_id"] = place.rpartition("/")[2]
        bound = bound_of(document)
        return {**document, "sealed": seal(public_of(view), ref.padded(DETAILS), bound)}


def newer(device: Device) -> NewDevice:
    """Return the same vault on a newer client."""
    return NewDevice(device.town, device.person, device.key, device.revision)


def upgrade(scene: Scene) -> tuple[NewDevice, NewDevice, ref.Hybrid]:
    """Bring the team to protocol 2."""
    admin, athlete = newer(scene.admin), newer(scene.athlete)
    admin.save_both()
    key, body = admin.key_body(scene.team)
    admin.person.post_json(f"{scene.team}/key", body, 201)
    return admin, athlete, key
