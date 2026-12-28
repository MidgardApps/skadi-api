"""Who is first on each board."""

from kit import Town
from league import boards, bring, league, training
from sections import add, ident, put


def _month(town: Town) -> dict[str, list[tuple[int, str, float]]]:
    """Return the boards of three people who trained differently."""
    team, (ana, rui, eva) = league(town, "Ana", "Rui", "Eva")
    bring(ana, team, training("2027-01-09", 12, best_5k=1450))
    bring(ana, team, training("2027-01-02", 8, best_1k=270))
    bring(ana, team, training("2026-12-20", 6))
    bring(rui, team, training("2027-01-08", 20, climb_m=900, surface="trail"))
    bring(eva, team, training("2027-01-08", 4, climb_m=0))
    return boards(ana, team)


def test_sums_and_best_efforts(town: Town) -> None:
    """Equal values share a place."""
    found = _month(town)
    assert found["distance"] == [(1, "Ana", 26000), (2, "Rui", 20000), (3, "Eva", 4000)]
    assert found["climb"] == [(1, "Rui", 900), (2, "Ana", 300)]
    assert found["fastest_1k"] == [(1, "Ana", 270), (2, "Eva", 280), (2, "Rui", 280)]
    assert found["fastest_5k"] == [(1, "Ana", 1450)]
    assert found["longest"][0] == (1, "Rui", 20000)
    assert found["runs"] == [(1, "Ana", 3), (2, "Eva", 1), (2, "Rui", 1)]


def test_weeks_and_climbs(town: Town) -> None:
    """What a single number does not show."""
    found = _month(town)
    # The week of the 20th, a week without a run, and then two weeks in a row.
    assert found["weeks"][0] == (1, "Ana", 2)
    # 45 metres for each kilometre. A short run does not count.
    assert found["steepest"] == [(1, "Rui", 45), (2, "Ana", 16.7)]
    # 6000 seconds over 20 kilometres and 900 metres up.
    assert found["trail_short"] == [(1, "Rui", 206.9)]
    assert not {"road_other", "trail_ultra", "fastest_10k"} & found.keys()


def test_a_month_a_year_and_all_time(town: Town) -> None:
    """A run counts in its own month. A month alone means nothing."""
    team, (ana,) = league(town, "Ana")
    bring(ana, team, training("2027-01-09", 12))
    bring(ana, team, training("2026-12-31", 8))
    bring(ana, team, training("2026-12-01", 7))
    sums = {
        query: boards(ana, team, f"kind=training{query}")["distance"][0][2]
        for query in ("", "&year=2027", "&year=2026", "&year=2026&month=12")
    }
    assert list(sums.values()) == [27000, 12000, 15000, 15000]
    assert boards(ana, team, "kind=training&year=2026&month=11") == {}
    path = f"{team}/league/boards?kind=training&month=1"
    assert ana.refused("GET", path, status=422) == "year_missing"


def test_a_section_has_its_own_boards(town: Town) -> None:
    """Only its members are on them, and the section of another team is unknown."""
    team, (ana, rui) = league(town, "Ana", "Rui")
    trail = add(ana, team, "Trail")
    put(ana, trail, rui)
    bring(ana, team, training())
    bring(rui, team, training())
    query = f"kind=training&section_id={ident(trail)}"
    assert boards(ana, team, query)["distance"] == [(1, "Rui", 12000)]
    other, (eva,) = league(town, "Eva")
    path = f"{other}/league/boards?{query}"
    assert eva.refused("GET", path, status=404) == "not_found"


def test_ten_places_and_the_own_one(town: Town) -> None:
    """Somebody further down still finds their place."""
    names = [f"Pessoa{at:02}" for at in range(12)]
    team, people = league(town, *names)
    for at, person in enumerate(people):
        bring(person, team, training(km=30 - at))
    assert len(boards(people[0], team)["distance"]) == 10
    assert boards(people[11], team)["distance"][-1] == (12, "Pessoa11", 19000)
