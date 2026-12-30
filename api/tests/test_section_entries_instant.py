"""Two people change one race at the same instant. The lock of the team lets one of them wait."""

from concurrent.futures import ThreadPoolExecutor

from kit import Town
from people import Json, Person
from season import calendar
from sections import of_section
from skadi.season.views import SeasonRace
from two_sections import owners, shared


def _status(person: Person, method: str, path: str, body: Json) -> int:
    """Send a request and return its status."""
    headers = {"x-csrf-token": person.csrf}
    return person.http.request(method, f"/api/v1{path}", json=body, headers=headers).status_code


def test_the_whole_team_and_a_section_cannot_both_win(town: Town) -> None:
    """No constraint of the database says so."""
    club = shared(town)
    race_id = club.race.rpartition("/")[2]
    for turn in range(5):
        for entry in club.ana.get(club.race, SeasonRace).entries:
            club.ana.call("DELETE", f"{club.race}?entry_id={entry.id}", None, 204)
        whole: Json = {"race_id": race_id, "section_id": None}
        own: Json = {**of_section(club.trail), "race_id": race_id}
        with ThreadPoolExecutor(2) as both:
            replies = [
                both.submit(_status, person, "POST", f"{club.team}/season", body)
                for person, body in ((club.ana, whole), (club.rui, own))
            ]
        assert sorted(reply.result() for reply in replies) == [201, 409], turn
        assert len(owners(club.ana, club.race)) == 1


def test_an_athlete_who_signs_up_twice_goes_once(town: Town) -> None:
    """Two tabs, one for each section."""
    club = shared(town)
    body: Json = {"distance_id": str(calendar(club.eva, club.team)[0].race.distances[0].id)}
    with ThreadPoolExecutor(2) as both:
        replies = [
            both.submit(_status, club.eva, "PUT", f"{club.race}/me?entry_id={entry}", body)
            for entry in (club.of_trail, club.of_road)
        ]
    assert sorted(reply.result() for reply in replies) == [200, 409]
