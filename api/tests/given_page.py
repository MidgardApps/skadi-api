"""An athlete who gives the page with the own result."""

from collections.abc import Callable
from dataclasses import dataclass, replace

from kit import Town
from list_race import ListRace
from people import Json
from skadi.app import create_app
from skadi.lists.pages import PageRefused
from skadi.results.entry import ResultView
from skadi.results.page_routes import PageState

PAGE = "https://resultados.example.org/corrida?id=7"


BODY: Json = {"address": PAGE, "distance_name": "Longo", "distance_km": 21.1}


@dataclass
class Given:
    """A race that is over, and the only page that the worker can open."""

    race: ListRace
    town: Town
    content: str = ""
    refusal: PageRefused | None = None
    opened: list[str] | None = None
    meanwhile: Callable[[], None] = lambda: None

    def read(self, address: str) -> str:
        """Return the page."""
        self.opened = [*(self.opened or []), address]
        self.meanwhile()
        if self.refusal is not None:
            raise self.refusal
        return self.content

    @property
    def path(self) -> str:
        """The route of the page."""
        return f"{self.race.path}/results/me/page"

    def ask(self, **change: str | float) -> PageState:
        """Give the page."""
        return self.race.rui.send("PUT", self.path, {**BODY, **change}, PageState, 202)

    def state(self) -> str:
        """Read what became of it."""
        return self.race.rui.get(self.path, PageState).state

    def own(self) -> ResultView | None:
        """Return the result of the athlete."""
        found = [one for one in self.race.results() if one.user_id == self.race.rui.id]
        return found[0] if found else None


def make_given(listed: ListRace) -> Given:
    """Return a race whose own page of results says nothing."""
    listed.town.pass_time(days=4)
    given = Given(listed, listed.town)
    lists = replace(listed.town.app.lists, read_given=given.read)
    app = replace(listed.town.app, lists=lists)
    given.town = Town(create_app(app.settings, app), app, listed.town.world)
    return given
