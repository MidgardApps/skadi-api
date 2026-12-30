"""A team with a ranking."""

from datetime import date, timedelta
from uuid import UUID

from calendar_kit import make_facts
from custom import cards
from kit import START, Town
from people import Json, Person
from season import choose, join
from skadi.catalog.queries import races_between
from skadi.scoring.paged import Ranking
from skadi.scoring.ranked import Ranked, rank
from skadi.scoring.saved import Panel, scoring_of
from skadi.teams.models import Team


class Club:
    """A team with some races, one of them in the season and one over."""

    def __init__(self, town: Town) -> None:
        """Build it."""
        self.town = town
        self.ana, self.rui = town.person("Ana"), town.person("Rui")
        self.team = town.team(self.ana, self.rui)
        for number in range(4):
            self.publish(f"Prova {number}", date(2027, 4, 11 + 5 * number), 38.8 + number)
        self.publish("Passada", START.date() - timedelta(days=9), 38.8)
        self.path = choose(town, self.ana, self.team, make_facts("Escolhida", date(2027, 4, 14)))
        self.mine = join(self.rui, self.path)
        self.ids = {card.name: card.id for card in cards(self.ana, self.team, "?first=2026-01-01")}
        candidate = f"{self.team}/season/{self.ids['Prova 0']}"
        self.ana.call("PUT", candidate, {"stage": "candidate"})
        ran: Json = {"distance_km": 10.0, "seconds": 3600}
        self.rui.call("PUT", f"{self.team}/races/{self.ids['Passada']}/results/me", ran)

    def publish(self, name: str, day: date, latitude: float, ident: UUID | None = None) -> None:
        """Let the calendar show a race of one organizer."""
        facts = make_facts(name, day)
        facts.latitude, facts.organizer_slug = latitude, "clube"
        self.town.world.calendar.put(facts, self.town.world.now, ident)

    def source(self, name: str) -> UUID:
        """Return the id of a race in the calendar."""
        (found,) = [key for key, it in self.town.world.calendar.races.items() if it.name == name]
        return found

    def calculated(self) -> list[Ranked]:
        """Score the races from today on without the stored rows, best first."""
        app = self.town.app
        with app.sessions() as db:
            team = db.get_one(Team, UUID(self.team.removeprefix("/teams/")))
            races = races_between(db, team.id, app.now().date(), None)
            panel = Panel(team)
            found = rank(app, db, panel, scoring_of(db, panel), races)
        return [item.ranked for item in sorted(found, key=lambda item: item.position.rank)]

    def shown(self, query: str = "", person: Person | None = None) -> list[Ranked]:
        """Return what the API says."""
        return (person or self.ana).get(f"{self.team}/ranking{query}", Ranking).items
