"""What one section decides stays out of the scores of another."""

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
    assert seen[chosen.rpartition("/")[2]].stage == "selected"
    ana.call("PUT", chosen, of_section(None))
    assert ranking_of(rui, trail)[near].score.clash


def test_the_marks_of_another_section_do_not_count(town: Town) -> None:
    """A priority changes the score where it was given."""
    ana, _, _, team, trail = club(town)
    road = add(ana, team, "Estrada", "road")
    chosen = choose(town, ana, team, terms={**of_section(road), "priority": 2})
    first = chosen.rpartition("/")[2]
    before = [ranking_of(ana, one)[first].score.parts for one in (road, trail)]
    ana.call("PUT", chosen, {**of_section(road), "priority": -2})
    after = [ranking_of(ana, one)[first].score.parts for one in (road, trail)]
    assert before[0] != after[0]
    assert before[1] == after[1]


def test_athletes_do_not_see_the_marks(town: Town) -> None:
    """Priority and quality feed the score, so only who decides about the race sees them."""
    ana, rui, eva, team, trail = club(town)
    race = choose(town, rui, team, terms={**of_section(trail), "priority": 2, "quality": -1})
    ana_sees, rui_sees, eva_sees = (
        person.get(race, SeasonRace).terms for person in (ana, rui, eva)
    )
    assert (ana_sees.priority, rui_sees.quality) == (2, -1)
    assert (eva_sees.priority, eva_sees.quality) == (0, 0)
    assert str(eva_sees.section_id) == ident(trail)
