"""A race whose results a worker looks for."""

from dataclasses import dataclass, replace
from datetime import timedelta

from calendar_kit import make_facts
from kit import Town
from list_kit import Web
from people import Person
from season import choose, join
from skadi.app import create_app
from skadi.lists.source import ListSource
from skadi.notices.routes import NoticePage
from skadi.results.entry import ResultView
from test_results import _results

LIST = "https://recordepessoal.pt/resultados?class=5"


@dataclass
class ListRace:
    """An admin, an athlete who runs, their race, and the sites."""

    town: Town
    web: Web
    ana: Person
    rui: Person
    team: str
    path: str

    def name(self, person: Person, *names: str) -> None:
        """Say how a person appears in lists."""
        person.call("PUT", "/me/result-names", {"names": list(names)}, 204)

    def after(self, days: int) -> None:
        """Wait until some days after the race, and let the worker run."""
        self.town.pass_time(days=days)
        self.town.work()

    def results(self) -> list[ResultView]:
        """Return what the admin sees."""
        return _results(self.ana, self.path)

    def told(self, person: Person) -> list[str]:
        """Return the kinds of the notices about results."""
        items = person.get("/me/notices", NoticePage).items
        return [item.kind for item in items if item.kind.startswith("result")]


def _switched_on(town: Town, web: Web) -> Town:
    """Return the same town with a worker that reads lists."""
    settings = town.app.settings.model_copy(update={"results_fetch": True})
    app = replace(town.app, settings=settings, lists=ListSource(web.read, web.ask))
    return Town(create_app(settings, app), app, town.world)


def make_race(town: Town) -> ListRace:
    """A race in three days, whose page of results is known."""
    web = Web()
    ready = _switched_on(town, web)
    ana, rui = ready.person("Ana"), ready.person("Rui")
    team = ready.team(ana, rui)
    facts = make_facts(start=ready.world.now.date() + timedelta(days=3))
    facts.results_url = LIST
    chosen = choose(ready, ana, team, facts)
    row = join(rui, chosen)
    ana.call("PATCH", f"{team}/enrollments/{row.id}", {"status": "approved"})
    return ListRace(ready, web, ana, rui, team, chosen.replace("/season/", "/races/"))
