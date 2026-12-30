"""A result that somebody deleted does not come back from the lists."""

from calendar_kit import make_facts
from list_kit import record_list, runner
from list_race import LIST, ListRace
from merge_kit import id_of, source_of
from season import choose
from sections import add, of_section, put
from test_results import RUN


def _found(listed: ListRace) -> str:
    """Let the worker find a result, and return its path."""
    listed.name(listed.rui, runner(7))
    listed.web.pages[LIST] = record_list(1, 60)
    listed.after(4)
    (row,) = listed.results()
    return f"{listed.team}/results/{row.id}"


def test_a_deleted_match_does_not_come_back(listed: ListRace) -> None:
    """The next steps after the race do not look for the athlete again."""
    listed.rui.call("DELETE", _found(listed), status=204)
    for _ in range(4):
        listed.after(3)
    listed.ana.sign_in()
    assert listed.results() == []


def test_a_typed_result_is_still_welcome(listed: ListRace) -> None:
    """Only the lists are refused, for one athlete and one race."""
    listed.rui.call("DELETE", _found(listed), status=204)
    listed.rui.call("PUT", f"{listed.path}/results/me", RUN)
    assert [row.seconds for row in listed.results()] == [4200]


def test_a_refusal_follows_a_race_that_the_calendar_joined(listed: ListRace) -> None:
    """Two events become one, and the wrong match stays away."""
    listed.rui.call("DELETE", _found(listed), status=204)
    town, old = listed.town, id_of(listed.path)
    facts = make_facts("Trail da Serra Nova", start=town.world.now.date())
    facts.results_url = LIST
    path = choose(town, listed.ana, listed.team, facts)
    new = id_of(path)
    town.world.calendar.merge(source_of(town, old), source_of(town, new), town.world.now)
    town.sync()
    before = len(listed.web.read_pages)
    listed.after(1)
    listed.after(1)
    assert listed.ana.call("GET", f"{path.replace('/season/', '/races/')}/results").content == b"[]"
    assert len(listed.web.read_pages) == before


def test_an_admin_of_the_section_answers_a_match(listed: ListRace) -> None:
    """The app shows them both buttons. An admin of another section gets nothing."""
    path = _found(listed)
    eva, gil = listed.town.person("Eva"), listed.town.person("Gil")
    for person in (eva, gil):
        listed.ana.call("POST", f"{listed.team}/invitations", {"email": person.email}, 201)
        person.call("POST", "/invitations/accept", {"token": listed.town.link(person.email)})
    trail, road = (add(listed.ana, listed.team, name) for name in ("Trail", "Estrada"))
    put(listed.ana, trail, eva, "admin")
    put(listed.ana, road, gil, "admin")
    listed.ana.call("PUT", listed.path.replace("/races/", "/season/"), of_section(trail))
    assert gil.refused("POST", f"{path}/confirm", status=404) == "not_found"
    assert gil.refused("DELETE", path, status=404) == "not_found"
    eva.call("POST", f"{path}/confirm", status=204)
    eva.call("DELETE", path, status=204)
    assert listed.results() == []
