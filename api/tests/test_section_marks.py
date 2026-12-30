"""What the choice of a race for one section does to the scores."""

from datetime import date

from calendar_kit import make_facts
from custom import cards
from kit import Town
from rankings import ranking_of
from season import choose
from sections import add, club, ident, of_section
from skadi.season.views import SeasonRace


def test_races_of_another_section_do_not_clash(town: Town) -> None:
    """A race of the whole team does."""
    ana, rui, _, team, trail = club(town)
    road = add(ana, team, "Estrada", "road")
    chosen = choose(town, ana, team, terms=of_section(road))
    town.world.calendar.put(make_facts("Perto", date(2027, 4, 12)), town.world.now)
    town.sync()
    (near,) = [str(card.id) for card in cards(ana, team) if card.name == "Perto"]
    clashes = [ranking_of(ana, one)[near].score.clash for one in (road, team)]
    assert clashes == [True, True]
    seen = ranking_of(rui, trail)
    assert not seen[near].score.clash
    # The other section can still choose the race for itself.
    assert seen[chosen.rpartition("/")[2]].stage is None
    ana.call("PUT", chosen, of_section(None))
    assert ranking_of(rui, trail)[near].score.clash


def test_the_marks_of_an_old_client_change_nothing(town: Town) -> None:
    """Version 1 of the API still takes the priority and the quality of a race, and answers 0."""
    ana, _, _, team, trail = club(town)
    chosen = choose(town, ana, team, terms=of_section(trail))
    first = chosen.rpartition("/")[2]
    before = ranking_of(ana, trail)[first].score
    ana.call("PUT", chosen, {**of_section(trail), "priority": 2, "quality": -1})
    assert ranking_of(ana, trail)[first].score == before
    terms = ana.get(chosen, SeasonRace).terms
    assert (terms.priority, terms.quality, str(terms.section_id)) == (0, 0, ident(trail))
