"""The time of a trip."""

from kit import Town
from people import Json
from season import choose


def test_a_trip_needs_a_time_zone(town: Town) -> None:
    """Without one, nobody knows when the car leaves."""
    ana = town.person("Ana")
    race = choose(town, ana, town.team(ana))
    offer: Json = {"kind": "car", "place": "Sete Rios", "places": 1}
    vague = offer | {"starts_at": "2027-04-11T06:00:00"}
    assert ana.refused("POST", f"{race}/trips", vague, 422) == "invalid_request"
