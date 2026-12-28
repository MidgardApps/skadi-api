"""From the end of a race to the results in the app."""

from list_kit import record_list, runner
from list_race import LIST, ListRace


def test_a_result_arrives_on_its_own(listed: ListRace) -> None:
    """The day after the listed. The list has 60 people, and one row is kept."""
    listed.name(listed.rui, runner(7))
    listed.web.pages[LIST] = record_list(1, 60)
    listed.after(4)
    (found,) = listed.results()
    assert (found.alias, found.seconds, found.overall_rank) == ("Rui", 2449, 7)
    assert (found.confirmed, found.finishers, found.distance_km) == (True, 60, 12.0)
    assert (listed.told(listed.rui), listed.told(listed.ana)) == (["result_added"], [])
    listed.after(1)
    assert listed.web.read_pages == [LIST]


def test_who_gave_no_name_is_not_looked_for(listed: ListRace) -> None:
    """The alias is not a permission to search."""
    listed.web.pages[LIST] = record_list(1, 60)
    listed.after(4)
    assert (listed.results(), listed.web.read_pages) == ([], [])


def test_a_doubt_goes_to_the_athlete(listed: ListRace) -> None:
    """An initial can be somebody else."""
    first, last = runner(7).split()
    listed.name(listed.rui, f"{first[0]}. {last}")
    listed.web.pages[LIST] = record_list(1, 9)
    listed.after(4)
    (found,) = listed.results()
    assert (found.confirmed, listed.told(listed.rui)) == (False, ["result_match"])


def test_late_results_are_found_at_a_later_step(listed: ListRace) -> None:
    """Nothing is told while a list is only missing."""
    listed.name(listed.rui, runner(7))
    listed.web.pages[LIST] = "<p>Em breve</p>"
    listed.after(4)
    listed.web.pages[LIST] = record_list(1, 60)
    listed.after(1)
    assert [found.seconds for found in listed.results()] == [2449]
    assert listed.told(listed.ana) == []
