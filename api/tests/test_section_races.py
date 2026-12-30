"""What an admin of a section does with its races, and only with those."""

from datetime import timedelta

from pydantic import TypeAdapter

from calendar_kit import make_facts
from kit import Town
from people import Json
from season import calendar, choose, join, rows
from sections import add, club, ident, of_section, put
from skadi.notices.routes import NoticePage
from skadi.season.budget_routes import Budget
from skadi.season.views import SeasonRace

_NOTHING = TypeAdapter(list[object])


def test_an_admin_of_a_section_runs_its_race(town: Town) -> None:
    """From the choice to the costs, the names to look for, and the results."""
    ana, rui, eva, team, trail = club(town)
    facts = make_facts(start=town.world.now.date() + timedelta(days=3))
    race = choose(town, rui, team, facts, of_section(trail))
    mine = join(eva, race)
    assert [row.alias for row in rows(rui, race).values()] == ["Eva"]
    path = f"{team}/enrollments/{mine.id}"
    rui.call("PATCH", path, {"status": "approved", "team_share_cents": 500})
    both: Json = {"enrollment_ids": [str(mine.id)], "status": "enrolled"}
    rui.call("POST", f"{team}/enrollments/progress", both, 204)
    query = f"{team}/budget?year=2027&section_id={ident(trail)}"
    assert [row.name for row in rui.get(query, Budget).athletes] == ["Eva"]
    assert rui.refused("GET", f"{team}/budget?year=2027") == "admin_only"
    assert len(_NOTHING.validate_json(rui.call("GET", f"{race}/wanted").content)) == 1
    town.pass_time(days=4)
    results = f"{race.replace('/season/', '/races/')}/results"
    found = {"user_id": str(eva.id), "confirmed": False, "distance_km": 12.0, "seconds": 4200}
    rui.post_json(results, {"rows": [found]}, 204)
    assert len(_NOTHING.validate_json(rui.call("GET", results).content)) == 1
    assert len(_NOTHING.validate_json(ana.call("GET", results).content)) == 1


def test_a_race_stays_in_its_section_until_somebody_moves_it(town: Town) -> None:
    """An app that does not know sections yet sends none."""
    ana, rui, _, team, trail = club(town)
    race = choose(town, ana, team, terms=of_section(trail))
    shown = rui.send("PUT", race, {"notes": "Levar frontal"}, SeasonRace)
    assert str(shown.terms.section_id) == ident(trail)
    assert rui.refused("PUT", race, of_section(None)) == "admin_only"
    unknown: Json = {"section_id": str(rui.id)}
    assert ana.refused("PUT", race, unknown, 404) == "not_found"
    ana.call("DELETE", trail, status=204)
    assert [card.terms.section_id for card in calendar(rui, team)] == [None]


def test_only_the_section_hears_about_its_race(town: Town) -> None:
    """The others still see it, and sign up once they are in the section."""
    ana, rui, eva, team, _ = club(town)
    road = add(ana, team, "Estrada", "road")
    put(ana, road, eva)
    race = choose(town, ana, team, terms=of_section(road))
    kinds = [[item.kind for item in who.get("/me/notices", NoticePage).items] for who in (eva, rui)]
    assert kinds == [["race_selected"], []]
    assert rui.refused("PUT", f"{race}/me", {}) == "not_in_section"
    put(rui, road, rui)
    assert join(rui, race).alias == "Rui"
    rui.call("DELETE", f"{road}/members/{rui.id}", status=204)
    assert join(rui, race, 1).distance_name != join(rui, race).distance_name
    rui.call("DELETE", f"{race}/me", status=204)
    assert rui.refused("PUT", f"{race}/me", {}) == "not_in_section"
