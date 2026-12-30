"""A team with a ranking, and everything that can change it."""

from collections.abc import Callable
from datetime import date, timedelta
from uuid import UUID

from calendar_kit import make_facts
from custom import cards, custom
from kit import START, Town
from people import Json, Person
from season import choose, join
from skadi.catalog.queries import races_between
from skadi.scoring.paged import Ranking
from skadi.scoring.presets import presets
from skadi.scoring.ranked import Ranked, rank
from skadi.scoring.saved import Panel, scoring_of
from skadi.season.views import EnrollmentView
from skadi.teams.models import Team

_HOME: Json = {"name": "Lobos", "home_label": "Porto", "home_lat": 41.15, "home_lon": -8.61}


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


def _settings(club: Club) -> None:
    """The admin chooses other weights."""
    club.ana.put_json(f"{club.team}/scoring", presets()[1].model_dump(mode="json"), 200)


def _home(club: Club) -> None:
    """The team moves."""
    club.ana.call("PUT", club.team, _HOME)


def _vote(club: Club) -> None:
    """An athlete wants a race."""
    club.rui.call("PUT", f"{club.team}/races/{club.ids['Prova 0']}/vote", {"value": 2}, 204)


def _rating(club: Club) -> None:
    """An athlete liked another race of the organizer."""
    path = f"{club.team}/races/{club.ids['Passada']}/ratings/me"
    club.rui.call("PUT", path, {"overall": 5}, 204)


def _again(club: Club) -> None:
    """The team would come back to a race of last year."""
    own = f"{club.team}/races/{club.ids['Passada']}"
    club.publish("Passada", date(2028, 1, 9), 38.8)
    club.town.sync()
    club.rui.call("PUT", f"{own}/ratings/me", {"overall": 3, "again": 2}, 204)


def _history(club: Club) -> None:
    """The admin imports a year."""
    rows = [{"year": 2025, "name": "Prova 0", "athletes": 6}]
    club.ana.post_json(f"{club.team}/history", {"rows": rows}, 204)


def _stage(club: Club) -> None:
    """Another race joins the season."""
    club.ana.call("PUT", f"{club.team}/season/{club.ids['Prova 3']}", {})


def _priority(club: Club) -> None:
    """A race of the season matters more."""
    club.ana.call("PUT", club.path, {"priority": 2})


def _own_race(club: Club) -> None:
    """The team adds a race of its own."""
    club.ana.call("POST", f"{club.team}/races", custom(), 201)


def _facts(club: Club) -> None:
    """The calendar moves a race."""
    club.publish("Prova 0", date(2027, 4, 15), 38.9, club.source("Prova 0"))
    club.town.sync()


def _merged(club: Club) -> None:
    """Two races of the calendar are one."""
    calendar = club.town.world.calendar
    calendar.merge(club.source("Prova 1"), club.source("Prova 2"), club.town.world.now)
    club.town.sync()


def _season(club: Club) -> None:
    """Some athletes ran a race of the same series."""
    path = f"{club.team}/enrollments/{club.mine.id}"
    for status in ("approved", "enrolled"):
        club.ana.send("PATCH", path, {"status": status}, EnrollmentView)
    club.publish("Escolhida", date(2028, 4, 12), 38.8)
    club.town.pass_time(days=(date(2027, 4, 15) - club.town.world.now.date()).days)
    club.town.sync()
    club.ana.sign_in()


CHANGES: dict[str, Callable[[Club], None]] = {
    "settings": _settings,
    "home": _home,
    "vote": _vote,
    "rating": _rating,
    "again": _again,
    "history": _history,
    "stage": _stage,
    "priority": _priority,
    "own race": _own_race,
    "facts": _facts,
    "merged": _merged,
    "season": _season,
}
