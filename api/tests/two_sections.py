"""A race that two sections of a team have at once."""

from dataclasses import dataclass

from kit import Town
from people import Json, Person
from season import calendar, choose
from sections import add, club, ident, of_section, put
from skadi.catalog.facts import Facts
from skadi.season.views import EnrollmentView, SeasonRace


@dataclass
class Shared:
    """Ana owns the team. Rui leads the trail section and Zé the road one. Eva is in both."""

    town: Town
    ana: Person
    rui: Person
    ze: Person
    eva: Person
    team: str
    trail: str
    road: str
    # The path of the race in the season, and the entry of each section.
    race: str
    of_trail: str
    of_road: str


def second(leader: Person, race: str, section: str | None, **terms: str) -> str:
    """Add an entry for another section and return its id."""
    team, _, race_id = race.partition("/season/")
    body: Json = {**of_section(section, **terms), "race_id": race_id}
    return str(leader.send("POST", f"{team}/season", body, SeasonRace, 201).entry_id)


def shared(town: Town, facts: Facts | None = None) -> Shared:
    """Choose one race for the trail section, and then for the road section."""
    ana, rui, eva, team, trail = club(town)
    ze = town.person("Zé")
    ana.call("POST", f"{team}/invitations", {"email": ze.email}, 201)
    ze.call("POST", "/invitations/accept", {"token": town.link(ze.email)})
    road = add(ana, team, "Estrada", "road")
    put(ana, road, ze, "admin")
    put(ana, road, eva)
    race = choose(town, rui, team, facts, of_section(trail))
    first = str(rui.get(race, SeasonRace).entry_id)
    other = second(ze, race, road)
    return Shared(town, ana, rui, ze, eva, team, trail, road, race, first, other)


def go(person: Person, race: str, entry: str) -> EnrollmentView:
    """Sign up with one entry, for the first distance."""
    team, _, race_id = race.partition("/season/")
    (card, *_) = [card for card in calendar(person, team) if str(card.race.id) == race_id]
    body: Json = {"distance_id": str(card.race.distances[0].id)}
    return person.send("PUT", f"{race}/me?entry_id={entry}", body, EnrollmentView)


def owners(person: Person, race: str) -> list[str | None]:
    """Return the sections that have the race, the oldest entry first."""
    return [
        str(row.section_id) if row.section_id else None
        for row in person.get(race, SeasonRace).entries
    ]


def sections(found: Shared) -> list[str | None]:
    """Return the ids of the two sections."""
    return [ident(found.trail), ident(found.road)]
