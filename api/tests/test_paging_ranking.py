"""Lists of races and scores come in pages (APP-PAGE-002)."""

from datetime import date

from calendar_kit import make_facts
from kit import START, Town
from people import Person
from skadi.scoring.presets import presets
from skadi.scoring.routes import Ranking


def _team(town: Town) -> tuple[Person, str]:
    """Return an admin and a team over a calendar of three races."""
    ana = town.person("Ana")
    team = town.team(ana)
    for number in range(3):
        facts = make_facts(f"Prova {number}", date(2027, 4, 11 + number))
        town.world.calendar.put(facts, START)
    town.sync()
    return ana, team


def test_a_cursor_of_other_settings_is_refused(town: Town) -> None:
    """New weights give a new order, and the page before no longer says where to go on."""
    ana, team = _team(town)
    first = ana.get(f"{team}/ranking?limit=1", Ranking)
    ana.call("PUT", f"{team}/scoring", presets()[1].model_dump(mode="json"))
    path = f"{team}/ranking?limit=1&cursor={first.next_cursor}"
    assert ana.refused("GET", path, status=422) == "invalid_cursor"


def test_the_ranking_comes_in_pages(town: Town) -> None:
    """The score is of the whole calendar, and the page is a part of the order."""
    ana, team = _team(town)
    whole = ana.get(f"{team}/ranking", Ranking)
    first = ana.get(f"{team}/ranking?limit=2", Ranking)
    assert whole.next_cursor is None
    assert first.next_cursor is not None
    last = ana.get(f"{team}/ranking?limit=2&cursor={first.next_cursor}", Ranking)
    assert [item.race_id for item in [*first.items, *last.items]] == [
        item.race_id for item in whole.items
    ]
    assert last.next_cursor is None
