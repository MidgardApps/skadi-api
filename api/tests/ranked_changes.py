"""Everything that can change the ranking of a team."""

from collections.abc import Callable
from datetime import date

from custom import custom
from people import Json
from ranked_club import Club
from skadi.scoring.presets import presets
from skadi.season.views import EnrollmentView

_HOME: Json = {"name": "Lobos", "home_label": "Porto", "home_lat": 41.15, "home_lon": -8.61}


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
