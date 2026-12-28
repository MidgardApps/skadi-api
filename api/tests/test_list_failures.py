"""One page that fails, or that nobody may read, does not cost the other lists."""

from list_kit import Web, clock, read, record_list, runner, table, who
from list_race import LIST, ListRace
from season import join
from skadi.lists.visits import Reading

RECORD = "https://recordepessoal.pt/resultados?class=5"
OTHER = "https://xistarca.pt/lista"
FORBIDDEN = "https://stopandgo.net/corrida/9"


def _lead_to(listed: ListRace, short: str, long: str | None = None) -> None:
    """Let the calendar name a page for the 12 km, and maybe another one for the 25 km."""
    calendar = listed.town.world.calendar
    ((ident, facts),) = calendar.races.items()
    facts.results_url = None
    for distance, address in zip(facts.active_distances(), (short, long), strict=True):
        distance.results_url = address
    calendar.put(facts, listed.town.world.now, ident)
    listed.town.sync()


def test_a_page_that_fails_does_not_lose_the_other_lists(listed: ListRace) -> None:
    """The result of the first list is kept, although the second one is down."""
    listed.name(listed.rui, runner(7))
    _lead_to(listed, LIST, OTHER)
    listed.web.pages[LIST] = record_list(1, 60)
    listed.after(4)
    assert [found.seconds for found in listed.results()] == [2449]


def test_a_race_on_a_forbidden_site_goes_to_who_decides(listed: ListRace) -> None:
    """Nobody waits for a list that is never read. The notice comes once."""
    listed.name(listed.rui, runner(7))
    _lead_to(listed, FORBIDDEN)
    listed.after(4)
    listed.after(1)
    assert listed.told(listed.ana) == ["results_unread"]
    assert listed.told(listed.rui) == []
    assert listed.web.read_pages == []


def test_nobody_is_told_when_nobody_waits(listed: ListRace) -> None:
    """Without a name for the lists there is nothing to look for."""
    _lead_to(listed, FORBIDDEN)
    listed.after(4)
    assert listed.told(listed.ana) == []


def test_an_unread_list_is_told_although_another_one_was_read(listed: ListRace) -> None:
    """Ana is in the list of the 25 km. The list with Rui is not understood."""
    listed.name(listed.rui, runner(7))
    listed.name(listed.ana, runner(3))
    row = join(listed.ana, listed.path.replace("/races/", "/season/"), distance=1)
    listed.ana.call("PATCH", f"{listed.team}/enrollments/{row.id}", {"status": "approved"})
    _lead_to(listed, OTHER, LIST)
    listed.web.pages[LIST] = record_list(1, 5)
    listed.web.pages[OTHER] = table(["#", "Quem", "T"], [["1", runner(7), clock(1)]] * 5)
    listed.after(4)
    assert [found.alias for found in listed.results()] == ["Ana"]
    assert "results_unread" in listed.told(listed.ana)


def test_finishers_are_unknown_when_a_page_is_not_understood() -> None:
    """Otherwise the count is too low, and every place looks better than it was."""
    odd = table(["#", "Quem", "T"], [["1", "x", "y"]] * 5)
    web = Web({RECORD: record_list(1, 60, pages=2), f"{RECORD}&pagina=2": odd})
    reading = read(web, RECORD, who(runner(7)), who("Zulmira Ninguém"))
    assert [found.finishers for found in reading.found] == [None]
    assert reading.unread


def test_finishers_are_unknown_when_a_page_fails() -> None:
    """The first page still counts for the athletes in it."""
    web = Web({RECORD: record_list(1, 60, pages=2)})
    reading = read(web, RECORD, who(runner(7)), who("Zulmira Ninguém"))
    assert [found.finishers for found in reading.found] == [None]
    assert (reading.unread, str(reading.failed)) == (False, "404")


def test_a_forbidden_page_is_never_asked_for() -> None:
    """The reader says so, and nothing is worth a second try."""
    web = Web()
    assert read(web, FORBIDDEN, who("Rita Lobo")) == Reading(unread=True)
    assert web.read_pages == []
