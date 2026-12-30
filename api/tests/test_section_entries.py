"""Two sections of a team have the same race, each with its own terms (SKA-040)."""

from kit import Town
from people import Json
from season import calendar
from sections import ident, of_section
from skadi.season.views import SeasonRace
from two_sections import owners, second, sections, shared


def test_each_section_has_its_own_terms(town: Town) -> None:
    """A change of one does not touch the other."""
    club = shared(town)
    ends = "2027-03-01T20:00:00Z"
    terms = of_section(club.road, stage="candidate", deadline=ends, notes="Autocarro")
    club.ze.call("PUT", f"{club.race}?entry_id={club.of_road}", terms)
    trail, road = (
        club.ana.get(f"{club.race}?entry_id={ident}", SeasonRace).terms
        for ident in (club.of_trail, club.of_road)
    )
    assert (trail.stage, trail.deadline, trail.notes) == ("selected", None, "")
    assert (road.stage, road.notes) == ("candidate", "Autocarro")
    assert set(owners(club.eva, club.race)) == set(sections(club))
    cards = calendar(club.eva, club.team)
    assert {str(card.entry_id) for card in cards} == {club.of_trail, club.of_road}


def test_a_leader_changes_only_the_entry_of_the_section(town: Town) -> None:
    """Neither with the id of the other entry, nor by moving an entry over the other."""
    club = shared(town)
    other = f"{club.race}?entry_id={club.of_road}"
    assert club.rui.refused("PUT", other, {}) == "admin_only"
    assert club.rui.refused("DELETE", other) == "admin_only"
    assert club.rui.refused("GET", f"{club.race}/enrollments?entry_id={club.of_road}") == (
        "admin_only"
    )
    path = f"{club.race}?entry_id={club.of_trail}"
    assert club.ana.refused("PUT", path, of_section(club.road), 409) == "already_there"
    assert club.ana.refused("PUT", path, of_section(None), 409) == "for_sections"
    unknown = f"{club.race}?entry_id={club.ana.id}"
    assert club.ana.refused("GET", unknown, status=404) == "not_found"
    assert club.ana.refused("PUT", unknown, {}, 404) == "not_found"


def test_the_whole_team_and_a_section_exclude_each_other(town: Town) -> None:
    """In both orders."""
    club = shared(town)
    race_id = club.race.rpartition("/")[2]
    path = f"{club.team}/season"
    whole: Json = {"race_id": race_id, "section_id": None}
    assert club.ana.refused("POST", path, whole, 409) == "for_sections"
    again: Json = {**of_section(club.trail), "race_id": race_id}
    assert club.rui.refused("POST", path, again, 409) == "already_there"
    for entry in (club.of_trail, club.of_road):
        club.ana.call("DELETE", f"{club.race}?entry_id={entry}", None, 204)
    second(club.ana, club.race, None)
    assert club.rui.refused("POST", path, again, 409) == "for_whole_team"
    assert club.ana.refused("POST", path, whole, 409) == "already_there"


def test_a_client_without_entries_changes_the_one_that_it_read(town: Town) -> None:
    """It sends back the section. Without one, the server does not guess."""
    club = shared(town)
    shown = club.ze.get(club.race, SeasonRace)
    assert str(shown.entry_id) == club.of_road
    club.ana.call("PUT", club.race, of_section(club.road, notes="Da estrada"))
    notes = [
        club.ana.get(f"{club.race}?entry_id={entry}", SeasonRace).terms.notes
        for entry in (club.of_trail, club.of_road)
    ]
    assert notes == ["", "Da estrada"]
    assert club.ana.refused("PUT", club.race, {}, 409) == "choose_entry"
    assert club.ana.refused("DELETE", club.race, status=409) == "choose_entry"
    # Zé leads one of them, so the request is clear.
    club.ze.call("DELETE", club.race, None, 204)
    assert owners(club.ana, club.race) == [ident(club.trail)]
