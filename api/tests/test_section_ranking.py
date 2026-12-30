"""How a section ranks races, apart from its team and from other sections."""

from datetime import date

from calendar_kit import make_facts
from custom import cards
from kit import Town
from people import Json, Person, plain
from season import choose
from sections import add, club, ident, of_section, put
from skadi.scoring.paged import Ranking
from skadi.scoring.presets import presets
from skadi.scoring.ranked import Ranked
from skadi.scoring.rules import Scoring
from skadi.season.views import SeasonRace


def _found(person: Person, where: str) -> dict[str, Ranked]:
    """Return the ranking of a team or a section by race."""
    items = person.get(f"{where}/ranking", Ranking).items
    return {str(item.race_id): item for item in items}


def test_a_section_starts_with_the_criteria_of_its_team(town: Town) -> None:
    """Without any, its kind decides. Each one changes alone afterwards."""
    ana, rui, _, team, trail = club(town)
    road, other = add(ana, team, "Estrada", "road"), add(ana, team, "Outra", "other")
    kinds = [ana.get(f"{one}/scoring", Scoring).preset for one in (trail, road, other)]
    assert kinds == ["trail", "road", "mixed"]
    ana.put_json(f"{team}/scoring", plain(presets()[3]), 200)
    young = add(ana, team, "Jovens", "road")
    rui.put_json(f"{trail}/scoring", plain(presets()[2]), 200)
    found = {one: ana.get(f"{one}/scoring", Scoring).preset for one in (team, trail, road, young)}
    assert list(found.values()) == ["youth", "mixed", "road", "youth"]
    repeated = presets()[0]
    repeated.criteria.append(repeated.criteria[0])
    assert b"repeated_criterion" in rui.put_json(f"{trail}/scoring", plain(repeated), 422)


def test_only_the_votes_of_the_section_count(town: Town) -> None:
    """The team counts all of them, and a new member brings the own vote."""
    ana, rui, eva, team, trail = club(town)
    race = choose(town, ana, team, terms={"stage": "candidate"}).rpartition("/")[2]
    before = _found(rui, trail)[race].score.total
    ana.call("PUT", f"{team}/races/{race}/vote", {"value": 0}, 204)
    assert _found(rui, trail)[race].score.total == before
    whole = _found(ana, team)[race].score.total
    eva.call("PUT", f"{team}/races/{race}/vote", {"value": 2}, 204)
    liked = _found(rui, trail)[race].score.total
    assert liked > before
    assert _found(ana, team)[race].score.total > whole
    put(ana, trail, ana)
    assert _found(rui, trail)[race].score.total < liked


def test_races_of_another_section_do_not_clash(town: Town) -> None:
    """A race of the whole team does. The marks of another section do not count either."""
    ana, rui, _, team, trail = club(town)
    road = add(ana, team, "Estrada", "road")
    marked: Json = {**of_section(road), "priority": 2}
    chosen = choose(town, ana, team, terms=marked)
    town.world.calendar.put(make_facts("Perto", date(2027, 4, 12)), town.world.now)
    town.sync()
    (near,) = [str(card.id) for card in cards(ana, team) if card.name == "Perto"]
    first = chosen.rpartition("/")[2]
    assert not _found(rui, trail)[near].score.clash
    assert _found(ana, road)[near].score.clash and _found(ana, team)[near].score.clash
    assert _found(rui, trail)[first].stage == "selected"
    ana.call("PUT", chosen, {**of_section(road), "priority": -2})
    marks = [_found(ana, one)[first].score.parts for one in (road, trail)]
    ana.call("PUT", chosen, marked)
    after = [_found(ana, one)[first].score.parts for one in (road, trail)]
    assert marks[0] != after[0] and marks[1] == after[1]
    ana.call("PUT", chosen, of_section(None))
    assert _found(rui, trail)[near].score.clash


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
