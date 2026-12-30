"""Athletes of a race that two sections have: enrollments, trips, and votes."""

import pytest
from pydantic import TypeAdapter

from kit import Town
from people import Json
from season import ENROLLMENTS
from sections import of_section
from skadi.season.views import SeasonRace
from skadi.social.trip_routes import TripView
from two_sections import go, shared

TRIPS = TypeAdapter(list[TripView])


def test_an_athlete_goes_once(town: Town) -> None:
    """Eva is in both sections. After she signs up, her entry is the one that she sees."""
    club = shared(town)
    go(club.eva, club.race, club.of_road)
    assert str(club.eva.get(club.race, SeasonRace).entry_id) == club.of_road
    path = f"{club.race}/me?entry_id={club.of_trail}"
    assert club.eva.refused("PUT", path, {}, 409) == "already_going"
    club.eva.call("DELETE", f"{club.race}/me", None, 204)
    assert go(club.eva, club.race, club.of_trail).status == "interested"


def test_an_admin_cannot_bring_back_a_second_enrollment(town: Town) -> None:
    """The cancelled one of the other section stays cancelled."""
    club = shared(town)
    old = go(club.eva, club.race, club.of_road)
    club.eva.call("DELETE", f"{club.race}/me", None, 204)
    go(club.eva, club.race, club.of_trail)
    path = f"{club.team}/enrollments/{old.id}"
    assert club.ze.refused("PATCH", path, {"status": "interested"}, 409) == "already_going"


def test_each_leader_reads_the_people_of_the_own_entry(town: Town) -> None:
    """Also without the id, because each of them leads only one."""
    club = shared(town)
    go(club.eva, club.race, club.of_road)
    path = f"{club.race}/enrollments"
    found = [
        ENROLLMENTS.validate_json(who.call("GET", path).content) for who in (club.rui, club.ze)
    ]
    assert [[row.alias for row in rows] for rows in found] == [[], ["Eva"]]


@pytest.mark.parametrize("entry", ["trail", "road"])
def test_trips_belong_to_an_entry(town: Town, entry: str) -> None:
    """Each section travels on its own."""
    club = shared(town)
    ids = {"trail": club.of_trail, "road": club.of_road}
    offer: Json = {"kind": "car", "place": "Mafra", "places": 3}
    path = f"{club.race}/trips?entry_id="
    club.eva.call("POST", f"{path}{ids[entry]}", offer, 204)
    sizes = {
        name: len(TRIPS.validate_json(club.eva.call("GET", f"{path}{ident}").content))
        for name, ident in ids.items()
    }
    assert sizes == {"trail": 0, "road": 0} | {entry: 1}


def test_a_vote_needs_a_candidate_of_the_own_section(town: Town) -> None:
    """The road section still considers the race, and the trail section has chosen it."""
    club = shared(town)
    vote = club.race.replace("/season/", "/races/") + "/vote"
    assert club.eva.refused("PUT", vote, {"value": 2}, 409) == "not_candidate"
    candidate = of_section(club.road, stage="candidate")
    club.ze.call("PUT", f"{club.race}?entry_id={club.of_road}", candidate)
    club.eva.call("PUT", vote, {"value": 2}, 204)
    assert club.rui.refused("PUT", vote, {"value": 2}) == "not_in_section"
