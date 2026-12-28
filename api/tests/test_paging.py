"""Lists of races and scores come in pages (APP-PAGE-002)."""

from datetime import date

import pytest
from sqlalchemy import Engine, event

from calendar_kit import make_facts
from jsonkit import rows
from kit import START, Town
from people import Person


def _team(town: Town) -> tuple[Person, str]:
    """Return an admin and a team over a calendar of three races."""
    ana = town.person("Ana")
    team = town.team(ana)
    for number in range(3):
        facts = make_facts(f"Prova {number}", date(2027, 4, 11 + number))
        town.world.calendar.put(facts, START)
    town.sync()
    return ana, team


def test_races_come_in_pages(town: Town) -> None:
    """A page of two, the cursor in a header, and the rest on the next page."""
    ana, team = _team(town)
    first = ana.call("GET", f"{team}/races?limit=2")
    assert [item["name"] for item in rows(first)] == ["Prova 0", "Prova 1"]
    cursor = first.headers["x-next-cursor"]
    second = ana.call("GET", f"{team}/races?limit=2&cursor={cursor}")
    assert [item["name"] for item in rows(second)] == ["Prova 2"]
    assert "x-next-cursor" not in second.headers
    everything = ana.call("GET", f"{team}/races")
    assert len(rows(everything)) == 3
    assert "x-next-cursor" not in everything.headers


def _same_day(town: Town, count: int) -> tuple[Person, str]:
    """Return an admin and a team over races that all start on one day, with one score."""
    ana = town.person("Ana")
    for number in range(count):
        town.world.calendar.put(make_facts(f"Prova {number}"), START)
    town.sync()
    return ana, town.team(ana)


def test_races_of_one_day_are_seen_once(town: Town) -> None:
    """The id breaks the tie, also when a race appears between two pages."""
    ana, team = _same_day(town, 5)
    seen, cursor = list[object](), ""
    while True:
        page = ana.call("GET", f"{team}/races?limit=2{cursor}")
        seen += [item["id"] for item in rows(page)]
        if "x-next-cursor" not in page.headers:
            break
        cursor = f"&cursor={page.headers['x-next-cursor']}"
        town.world.calendar.put(make_facts("Antes", date(2027, 2, 1)), town.world.now)
        town.sync()
    assert len(seen) == len(set(seen)) == 5


def test_a_cursor_belongs_to_its_filter(town: Town) -> None:
    """Another period, or the other list, refuses it."""
    ana, team = _same_day(town, 3)
    period = "first=2027-04-01"
    cursor = ana.call("GET", f"{team}/races?limit=1&{period}").headers["x-next-cursor"]
    ana.call("GET", f"{team}/races?limit=1&{period}&cursor={cursor}")
    for path in ("races?", "races?first=2027-04-02&", "ranking?first=2027-04-01&"):
        asked = f"{team}/{path}limit=1&cursor={cursor}"
        assert ana.refused("GET", asked, status=422) == "invalid_cursor"


def test_a_page_reads_only_its_own_races(town: Town, engine: Engine) -> None:
    """The database cuts the page (APP-SQL-003)."""
    ana, team = _same_day(town, 4)
    said = list[str]()

    def listen(_conn: object, _cursor: object, statement: str, *_: object) -> None:
        said.append(statement)

    event.listen(engine, "before_cursor_execute", listen)
    try:
        ana.call("GET", f"{team}/races?limit=2")
    finally:
        event.remove(engine, "before_cursor_execute", listen)
    (listed,) = [text for text in said if "FROM races" in text]
    assert "LIMIT" in listed


@pytest.mark.parametrize(
    "query", ["limit=0", "limit=501", "cursor=nonsense", "cursor=-4", "cursor=eDU"]
)
def test_a_bad_page_is_refused(town: Town, query: str) -> None:
    """The limit has bounds, and a cursor is one that the service gave."""
    ana, team = _team(town)
    assert ana.refused("GET", f"{team}/races?{query}", status=422) in {
        "invalid_request",
        "invalid_cursor",
    }
    assert ana.refused("GET", f"{team}/ranking?{query}", status=422) in {
        "invalid_request",
        "invalid_cursor",
    }
