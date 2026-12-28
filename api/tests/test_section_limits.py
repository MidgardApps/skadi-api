"""What an admin of a section may not do."""

from pydantic import TypeAdapter

from custom import custom
from kit import Town
from people import Json
from season import choose, join
from sections import add, club, of_section

_NOTHING = TypeAdapter(list[object])


def test_the_races_of_others_stay_closed(town: Town) -> None:
    """Those of the whole team and of another section."""
    ana, rui, eva, team, trail = club(town)
    road = add(ana, team, "Estrada", "road")
    race = choose(town, ana, team, terms=of_section(None))
    mine = join(eva, race)
    both: Json = {"enrollment_ids": [str(mine.id)], "status": "approved"}
    for section in (None, road):
        ana.call("PUT", race, of_section(section))
        calls: list[tuple[str, str, Json]] = [
            ("PUT", race, of_section(trail)),
            ("PUT", race, {}),
            ("DELETE", race, {}),
            ("GET", f"{race}/enrollments", {}),
            ("GET", f"{race}/wanted", {}),
            ("PATCH", f"{team}/enrollments/{mine.id}", {"status": "approved"}),
            ("POST", f"{team}/enrollments/progress", both),
        ]
        assert {rui.refused(*call) for call in calls} == {"admin_only"}
        results = f"{race.replace('/season/', '/races/')}/results"
        row = {"user_id": str(eva.id), "confirmed": True, "distance_km": 9.0, "seconds": 4200}
        assert b"admin_only" in rui.post_json(results, {"rows": [row]}, 403)
    assert eva.refused("GET", f"{race}/enrollments") == "admin_only"


def test_an_admin_of_a_section_can_add_a_race(town: Town) -> None:
    """One that the calendar does not have. Only an admin of the team changes it."""
    _, rui, eva, team, _ = club(town)
    assert eva.refused("POST", f"{team}/races", custom()) == "admin_only"
    rui.call("POST", f"{team}/races", custom(), 201)


def test_an_admin_of_a_section_gets_no_personal_data(town: Town) -> None:
    """The key of the team stays with the admins of the team."""
    _, rui, eva, team, trail = club(town)
    race = choose(town, rui, team, terms=of_section(trail))
    chosen: Json = {"enrollment_ids": [str(join(eva, race).id)]}
    asked: Json = {**chosen, "fields": ["full_name"]}
    assert rui.refused("POST", f"{team}/envelopes/ask", asked) == "admin_only"
    for path in ("open", "exported"):
        assert rui.refused("POST", f"{team}/envelopes/{path}", chosen) == "admin_only"
