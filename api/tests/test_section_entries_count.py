"""A race of two sections counts once for the team, and for each section only its people."""

from datetime import date, timedelta

import pytest
from pydantic import TypeAdapter

from calendar_kit import make_facts
from kit import Town
from people import Json
from sections import ident, of_section
from skadi.results.statistics_routes import Statistics
from skadi.season.budget_routes import Budget
from skadi.season.views import EnrollmentView
from skadi.social.again_routes import Review
from two_sections import Shared, go, shared

REVIEWS = TypeAdapter(list[Review])


@pytest.fixture(name="ran")
def _ran(town: Town) -> Shared:
    """Eva ran for the trail section and Zé for the road section, and the team paid both."""
    club = shared(town, make_facts(start=town.world.now.date() + timedelta(days=5)))
    runs = (
        (club.eva, club.rui, club.of_trail, club.trail),
        (club.ze, club.ze, club.of_road, club.road),
    )
    for person, leader, entry, section in runs:
        paid: Json = {**of_section(section), "subsidy_kind": "cap", "subsidy_value": 500}
        leader.call("PUT", f"{club.race}?entry_id={entry}", paid)
        path = f"{club.team}/enrollments/{go(person, club.race, entry).id}"
        for status in ("approved", "enrolled"):
            leader.send("PATCH", path, {"status": status}, EnrollmentView)
    town.pass_time(days=10)
    for person in (club.ana, club.rui, club.ze, club.eva):
        person.sign_in()
    for person in (club.eva, club.ze):
        result: Json = {"distance_km": 12, "seconds": 5000, "elevation_gain_m": 100}
        person.call("PUT", club.race.replace("/season/", "/races/") + "/results/me", result)
    return club


def test_the_statistics_of_a_section_have_its_runners(ran: Shared) -> None:
    """The team has both, and counts one race."""
    path = f"{ran.team}/statistics"
    whole = ran.ana.get(path, Statistics)
    parts = [
        ran.ana.get(f"{path}?section_id={ident(section)}", Statistics)
        for section in (ran.trail, ran.road)
    ]
    assert sorted(row.alias for row in whole.athletes) == ["Eva", "Zé"]
    assert [[row.alias for row in part.athletes] for part in parts] == [["Eva"], ["Zé"]]
    totals = [
        (year.races, year.starts, year.team_cents)
        for part in (whole, *parts)
        for year in part.years
    ]
    assert totals == [(1, 2, 1000), (1, 1, 500), (1, 1, 500)]


def test_the_budget_has_a_line_for_each_section(ran: Shared) -> None:
    """The sum is what the team paid."""
    year = f"year={date(2027, 1, 1).year}"
    found = ran.ana.get(f"{ran.team}/budget?{year}", Budget)
    assert {str(row.section_id): row.team_cents for row in found.races} == {
        ident(ran.trail): 500,
        ident(ran.road): 500,
    }
    assert [row.enrollments for row in found.athletes] == [1, 1]
    own = ran.ze.get(f"{ran.team}/budget?{year}&section_id={ident(ran.road)}", Budget)
    assert [row.team_cents for row in own.races] == [500]


def test_each_leader_looks_back_at_the_own_race(ran: Shared) -> None:
    """The owner sees both lines."""
    path = f"{ran.team}/reviews?year=2027"
    found = [
        {str(row.entry_id) for row in REVIEWS.validate_json(who.call("GET", path).content)}
        for who in (ran.ana, ran.rui, ran.ze)
    ]
    assert found == [{ran.of_trail, ran.of_road}, {ran.of_trail}, {ran.of_road}]


def test_any_leader_of_the_race_enters_its_results(ran: Shared) -> None:
    """A result belongs to the race, and not to a section."""
    path = ran.race.replace("/season/", "/races/") + "/circuits"
    for leader in (ran.rui, ran.ze):
        leader.call("PUT", path, {"names": ["Desafio"]})
    assert ran.eva.refused("PUT", path, {"names": []}) == "admin_only"
