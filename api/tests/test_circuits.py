"""The circuits of the calendar and of a team, and how the team did in them."""

from datetime import date

from calendar_kit import make_facts
from circuit_kit import CUP, circuit_season, circuits_of, give_circuits, in_circuits, ran
from kit import Town
from season import choose
from skadi.circuits.routes import CircuitSeason, RaceCircuits


def test_a_circuit_of_the_calendar_shows_who_ran_its_races(town: Town) -> None:
    """Whoever finished more races comes first. There are no points."""
    ana, rui = town.person("Ana"), town.person("Rui")
    team = town.team(ana, rui)
    first = choose(town, ana, team, in_circuits("Trail Um", date(2027, 1, 11), CUP))
    second = choose(town, ana, team, in_circuits("Trail Dois", date(2027, 1, 12), CUP))
    choose(town, ana, team, in_circuits("Trail de 2028", date(2028, 1, 9), CUP))
    choose(town, ana, team, make_facts("Sem circuito"))
    assert circuits_of(rui, team) == [(CUP, [2028, 2027])]
    town.pass_time(days=5)
    ran(ana, first)
    ran(ana, second, outcome="dnf", seconds=None, overall_rank=None)
    ran(rui, second)
    ran(rui, first, seconds=4000)
    found = circuit_season(rui, team, CUP, 2027)
    assert [race.name for race in found.races] == ["Trail Um", "Trail Dois"]
    assert [
        (athlete.alias, [(row.outcome, row.seconds) for row in athlete.results])
        for athlete in found.athletes
    ] == [
        ("Rui", [("finished", 4000), ("finished", 5000)]),
        ("Ana", [("finished", 5000), ("dnf", None)]),
    ]
    assert circuit_season(rui, team, CUP, 2026) == CircuitSeason(races=[], athletes=[])


def test_a_team_adds_circuits_that_the_calendar_does_not_know(town: Town) -> None:
    """Capital letters make no other circuit, and only an admin decides."""
    ana, rui = town.person("Ana"), town.person("Rui")
    team = town.team(ana, rui)
    known = choose(town, ana, team, in_circuits("Trail Um", date(2027, 4, 11), CUP))
    other = choose(town, ana, team, make_facts("Trail Dois"))
    given = give_circuits(ana, known, CUP.upper(), "Desafio", "desafio")
    assert (given.calendar, given.team) == ([CUP], ["Desafio"])
    give_circuits(ana, other, CUP.lower())
    assert circuits_of(rui, team) == [("Desafio", [2027]), (CUP, [2027])]
    assert len(circuit_season(rui, team, CUP, 2027).races) == 2
    path = f"{other.replace('/season/', '/races/')}/circuits"
    assert rui.refused("PUT", path, {"names": []}) == "admin_only"
    assert rui.get(path, RaceCircuits).team == [CUP.lower()]
    give_circuits(ana, other)
    assert len(circuit_season(rui, team, CUP, 2027).races) == 1


def test_another_team_does_not_see_the_circuits_of_a_team(town: Town) -> None:
    """The same race has other circuits there."""
    ana, eva = town.person("Ana"), town.person("Eva")
    team, other = town.team(ana), town.team(eva)
    race = choose(town, ana, team)
    give_circuits(ana, race, "Desafio")
    there = race.replace(team, other)
    eva.call("PUT", there, {})
    assert circuits_of(eva, other) == []
    assert give_circuits(eva, there, "Taça").team == ["Taça"]
    assert circuits_of(ana, team) == [("Desafio", [2027])]
