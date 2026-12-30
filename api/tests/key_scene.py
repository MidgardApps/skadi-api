"""A race of two sections, with devices that know the keys of sections."""

from dataclasses import dataclass
from typing import Self

import reference as ref
from devices_2_1 import SectionDevice
from kit import Town
from log import check, read_log
from people import Json, Person
from season import ENROLLMENTS
from skadi.season.views import EnrollmentView, SeasonRace
from skadi.vault.documents import EnvelopeBody
from skadi.vault.key_views import KeyView
from two_sections import Shared, go, shared
from vaults import ENVELOPES


@dataclass
class KeyScene:
    """Ana owns the team, Rui leads trail, Zé leads road, and Eva runs with both."""

    club: Shared
    ana: SectionDevice
    rui: SectionDevice
    ze: SectionDevice
    eva: SectionDevice
    team_key: ref.Hybrid

    @classmethod
    def make(cls, town: Town) -> Self:
        """Give everybody a vault, and the team a key."""
        club = shared(town)
        people = (club.ana, club.rui, club.ze, club.eva)
        ana, rui, ze, eva = (SectionDevice(town, person) for person in people)
        for device in (ana, rui, ze, eva):
            device.save_both()
        key, body = ana.key_body(club.team)
        ana.person.post_json(f"{club.team}/key", body, 201)
        return cls(club, ana, rui, ze, eva, key)

    def start(self, place: str, maker: SectionDevice, *others: SectionDevice) -> ref.Hybrid:
        """Let an admin make the next key of a section."""
        key, body = maker.section_body(place, *others)
        maker.person.post_json(f"{place}/key", body, 201)
        return key

    def share(self, entry: str, place: str | None = None) -> EnrollmentView:
        """Let Eva go with one entry, and share her data with a section or with the team."""
        mine = go(self.eva.person, self.club.race, entry)
        self.eva.person.post_json(
            "/me/envelopes", self.eva.envelope_both(self.club.race, mine, place), 201
        )
        return mine

    def state(self) -> str:
        """Return what admins see about the data of Eva, in the entry with which she goes."""
        race, ana = self.club.race, self.club.ana
        for entry in ana.get(race, SeasonRace).entries:
            raw = ana.call("GET", f"{race}/enrollments?entry_id={entry.id}").content
            for row in ENROLLMENTS.validate_json(raw):
                if row.alias == "Eva":
                    return row.data
        return "nobody"

    def last(self) -> str:
        """Return the last action in the log of Eva."""
        return check(read_log(self.eva.person))[-1].action

    def usable(self) -> tuple[bool, bool, bool]:
        """Tell which keys can be used: of the team, of trail, and of road."""
        team, trail, road = (
            self.club.ana.get(f"{place}/key", KeyView).usable
            for place in (self.club.team, self.club.trail, self.club.road)
        )
        return team, trail, road


def chosen(*rows_: EnrollmentView) -> Json:
    """Name enrollments, as admins do."""
    return {"enrollment_ids": [str(row.id) for row in rows_]}


def opened(admin: Person, team: str, *rows_: EnrollmentView) -> list[EnvelopeBody]:
    """Fetch envelopes."""
    raw = admin.post_json(f"{team}/envelopes/open", chosen(*rows_), 200)
    return ENVELOPES.validate_json(raw)


def with_both_keys(town: Town) -> KeyScene:
    """Give both sections a key, and let Eva share with the trail section."""
    scene = KeyScene.make(town)
    scene.start(scene.club.trail, scene.rui, scene.ana)
    scene.start(scene.club.road, scene.ze, scene.ana)
    scene.share(scene.club.of_trail, scene.club.trail)
    return scene
