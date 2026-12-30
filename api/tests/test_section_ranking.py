"""How a section ranks races, apart from its team and from other sections."""

from datetime import date

from calendar_kit import make_facts
from kit import Town
from people import Json, plain
from rankings import ranking_of
from season import choose
from sections import add, club, put
from skadi.scoring.paged import Ranking
from skadi.scoring.presets import presets
from skadi.scoring.rules import Scoring

# What an old client sends for a club with road and trail. The numbers stay, as the own ones.
_ROAD_AND_TRAIL: Json = {**presets()[1].model_dump(mode="json"), "preset": "mixed"}


def test_a_section_starts_with_the_criteria_of_its_team(town: Town) -> None:
    """Without any, its kind decides. Each one changes alone afterwards."""
    ana, rui, _, team, trail = club(town)
    road, other = add(ana, team, "Estrada", "road"), add(ana, team, "Outra", "other")
    kinds = [ana.get(f"{one}/scoring", Scoring).preset for one in (trail, road, other)]
    assert kinds == ["trail", "road", "trail"]
    ana.put_json(f"{team}/scoring", plain(presets()[2]), 200)
    young = add(ana, team, "Jovens", "road")
    rui.put_json(f"{trail}/scoring", _ROAD_AND_TRAIL, 200)
    found = {one: ana.get(f"{one}/scoring", Scoring).preset for one in (team, trail, road, young)}
    assert list(found.values()) == ["youth", "own", "road", "youth"]
    repeated = presets()[0]
    repeated.criteria.append(repeated.criteria[0])
    assert b"repeated_criterion" in rui.put_json(f"{trail}/scoring", plain(repeated), 422)


def test_only_the_votes_of_the_section_count(town: Town) -> None:
    """The team counts all of them, and a new member brings the own vote."""
    ana, rui, eva, team, trail = club(town)
    race = choose(town, ana, team, terms={"stage": "candidate"}).rpartition("/")[2]
    before = ranking_of(rui, trail)[race].score.total
    ana.call("PUT", f"{team}/races/{race}/vote", {"value": 0}, 204)
    assert ranking_of(rui, trail)[race].score.total == before
    whole = ranking_of(ana, team)[race].score.total
    eva.call("PUT", f"{team}/races/{race}/vote", {"value": 2}, 204)
    liked = ranking_of(rui, trail)[race].score.total
    assert liked > before
    assert ranking_of(ana, team)[race].score.total > whole
    put(ana, trail, ana)
    assert ranking_of(rui, trail)[race].score.total < liked


def test_a_page_belongs_to_one_section(town: Town) -> None:
    """The cursor of one is refused by another. A trial stores nothing."""
    ana, rui, _, team, trail = club(town)
    road = add(ana, team, "Estrada", "trail")
    for number in range(3):
        town.world.calendar.put(make_facts(f"Prova {number}", date(2027, 5, 1)), town.world.now)
    town.sync()
    first = rui.get(f"{trail}/ranking?limit=2", Ranking)
    rest = rui.get(f"{trail}/ranking?limit=2&cursor={first.next_cursor}", Ranking)
    assert len({item.race_id for item in [*first.items, *rest.items]}) == 3
    path = f"{road}/ranking?limit=2&cursor={first.next_cursor}"
    assert ana.refused("GET", path, status=422) == "invalid_cursor"
    body = plain(presets()[1])
    trial = Ranking.model_validate_json(rui.post_json(f"{trail}/ranking/preview", body, 200))
    assert (trial.scoring.preset, len(trial.items)) == ("road", 3)
    assert rui.get(f"{trail}/scoring", Scoring).preset == "trail"
