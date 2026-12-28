"""What happens to the circuits of a team when a race is joined or deleted."""

from calendar_kit import make_facts
from circuit_kit import give_circuits
from custom import cards, custom
from kit import Town
from merge_kit import id_of, source_of
from season import choose
from skadi.circuits.routes import RaceCircuits


def test_the_circuits_follow_a_race_that_the_calendar_joined(town: Town) -> None:
    """The kept race gets the names of both."""
    ana = town.person("Ana")
    team = town.team(ana)
    old, new = choose(town, ana, team), choose(town, ana, team, make_facts("Trail Novo"))
    give_circuits(ana, old, "Desafio", "Taça")
    give_circuits(ana, new, "Taça")
    gone, kept = source_of(town, id_of(old)), source_of(town, id_of(new))
    town.world.calendar.merge(gone, kept, town.world.now)
    town.sync()
    path = f"{new.replace('/season/', '/races/')}/circuits"
    assert ana.get(path, RaceCircuits).team == ["Desafio", "Taça"]


def test_a_deleted_race_takes_its_circuits_along(town: Town) -> None:
    """A race that the team added goes with its circuits."""
    ana = town.person("Ana")
    team = town.team(ana)
    ana.call("POST", f"{team}/races", custom(), 201)
    (card,) = cards(ana, team)
    race = f"{team}/races/{card.id}"
    ana.send("PUT", f"{race}/circuits", {"names": ["Desafio"]}, RaceCircuits)
    ana.call("DELETE", race, status=204)
    assert cards(ana, team) == []
