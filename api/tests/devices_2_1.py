"""What a client of protocol 2.1 does with the key of a section. Only tests can decrypt."""

import reference as ref
from devices_2 import NewDevice
from sealing_2 import new_pair, seal
from skadi.vault.key_views import KeyView


class SectionDevice(NewDevice):
    """A device whose client knows the keys of sections."""

    def section_body(
        self, place: str, *others: "SectionDevice"
    ) -> tuple[ref.Hybrid, dict[str, object]]:
        """Write the next key of a section. `place` is its path."""
        version, key = self.person.get(f"{place}/key", KeyView).version + 1, new_pair()
        point, lattice = key.public()
        wraps = [self.wrap_section(place, version, key, admin) for admin in (self, *others)]
        body = {"version": version, "public_key": ref.b64(point), "wraps": wraps}
        return key, {**body, "kem_public_key": ref.b64(lattice)}

    def wrap_section(
        self, place: str, version: int, key: ref.Hybrid, admin: "SectionDevice"
    ) -> dict[str, object]:
        """Seal the private keys of a section to an admin."""
        bound = _section_bound(place, version, admin)
        plaintext = key.lattice.private_bytes_raw() + ref.pkcs8(key.curve)
        return {
            "user_id": str(admin.person.id),
            "sealed": seal(admin.pair.public(), plaintext, bound),
        }

    def open_section_key(self, place: str) -> ref.Hybrid:
        """Open the own copy of the key of a section."""
        view = self.person.get(f"{place}/key", KeyView)
        assert view.own_wrap is not None
        return self.opened(view.own_wrap, _section_bound(place, view.version, self))


def _section_bound(place: str, version: int, admin: SectionDevice) -> bytes:
    """Return what is authenticated with the copy of the key of a section."""
    team, _, section = place.partition("/sections/")
    lines = (team[7:], section, version, str(admin.person.id))
    return ref.context("skadi/section-key/1", *lines)
