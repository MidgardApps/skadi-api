"""Trips to a race."""

from pydantic import TypeAdapter

from kit import Town
from people import Json, Person
from season import choose
from skadi.social.trip_routes import TripView

TRIPS = TypeAdapter(list[TripView])


def _trips(person: Person, race: str) -> list[TripView]:
    """List the offers for a race."""
    return TRIPS.validate_json(person.call("GET", f"{race}/trips").content)


def test_a_car_fills_up(town: Town) -> None:
    """The driver has a place already."""
    ana, rui, eva = town.person("Ana"), town.person("Rui"), town.person("Eva")
    team = town.team(ana, rui, eva)
    race = choose(town, ana, team)
    offer: Json = {"kind": "car", "place": "Sete Rios", "places": 1}
    rui.call("POST", f"{race}/trips", offer, 204)
    path = f"{team}/trips/{_trips(eva, race)[0].id}"
    assert rui.refused("PUT", f"{path}/place", status=409) == "own_trip"
    for _ in range(2):
        eva.call("PUT", f"{path}/place", status=204)
    assert ana.refused("PUT", f"{path}/place", status=409) == "trip_full"
    assert [guest.alias for guest in _trips(ana, race)[0].guests] == ["Eva"]
    eva.call("DELETE", f"{path}/place", status=204)
    assert eva.refused("DELETE", f"{path}/place", status=404) == "not_found"
    assert eva.refused("DELETE", path) == "not_yours"
    ana.call("DELETE", path, status=204)
    assert ana.refused("DELETE", path, status=404) == "not_found"
