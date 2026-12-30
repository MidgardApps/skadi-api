"""The statistics of one section of a team."""

from datetime import date
from uuid import UUID

import pytest

from calendar_kit import make_facts
from kit import Town
from people import Json, Person
from season import choose, join
from sections import club, ident, of_section
from skadi.results.statistics_routes import Statistics
from skadi.season.views import EnrollmentView

type Ran = tuple[Person, Person, Person, str, str]


@pytest.fixture(name="ran")
def _ran(town: Town) -> Ran:
    """Let Eva run a race of the section and one of the whole team."""
    ana, rui, eva, team, trail = club(town)
    paid: Json = {**of_section(trail), "subsidy_kind": "cap", "subsidy_value": 500}
    hill = choose(town, ana, team, make_facts("Serra", date(2027, 1, 20)), paid)
    town_race = choose(town, ana, team, make_facts("Cidade", date(2027, 1, 21)))
    path = f"{team}/enrollments/{join(eva, hill).id}"
    for status in ("approved", "enrolled"):
        ana.send("PATCH", path, {"status": status}, EnrollmentView)
    rows = [{"year": 2023, "name": "Serra", "athletes": 6}]
    ana.post_json(f"{team}/history", {"rows": rows}, 204)
    town.pass_time(days=15)
    for person in (ana, rui, eva):
        person.sign_in()
    for race, climb in ((hill, 900), (town_race, 30)):
        result: Json = {"distance_km": 12, "seconds": 5000, "elevation_gain_m": climb}
        eva.call("PUT", race.replace("/season/", "/races/") + "/results/me", result)
    return ana, rui, eva, team, f"{team}/statistics?section_id={ident(trail)}"


def test_a_section_counts_only_its_races(ran: Ran) -> None:
    """The import knows no sections, so its years stay out."""
    _, rui, _, team, own = ran
    found, whole = rui.get(own, Statistics), rui.get(f"{team}/statistics", Statistics)
    assert [row.gain_m for row in found.athletes] == [900]
    assert [row.gain_m for row in whole.athletes] == [930]
    years = [(item.year, item.races, item.starts, item.team_cents) for item in found.years]
    assert years == [(2027, 1, 1, 500)]


def test_only_who_leads_the_section_sees_what_the_team_paid(ran: Ran) -> None:
    """Rui leads the section and not the team, and Eva is an athlete."""
    _, rui, eva, team, own = ran
    assert rui.get(f"{team}/statistics", Statistics).years[-1].team_cents is None
    assert eva.get(own, Statistics).years[0].team_cents is None


def test_an_unknown_section_has_no_statistics(ran: Ran) -> None:
    """A made-up id is not an empty section."""
    ana, _, _, team, _ = ran
    stranger = f"{team}/statistics?section_id={UUID(int=7)}"
    assert ana.refused("GET", stranger, status=404) == "not_found"
