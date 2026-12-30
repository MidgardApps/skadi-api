"""Return the ranking of a team or a section, a page at a time."""

from dataclasses import dataclass
from datetime import date

from pydantic import BaseModel
from sqlalchemy.orm import Session

from skadi.catalog.queries import races_between
from skadi.deps import Context
from skadi.errors import ApiError
from skadi.paging import MOST, Page, encode
from skadi.scoring.ranked import Ranked, Scored, rank
from skadi.scoring.rules import Scoring
from skadi.scoring.saved import Panel, keep_scoring, scoring_of
from skadi.scoring.stored import refresh, score_page
from skadi.teams.queries import lock_team


class Ranking(BaseModel):
    """The settings and the scores that follow from them."""

    scoring: Scoring
    items: list[Ranked]
    # Where the next page starts, or nothing on the last page.
    next_cursor: str | None = None


@dataclass(frozen=True)
class Reader:
    """Somebody who asks for a page of a ranking."""

    app: Context
    db: Session
    panel: Panel
    paging: Page

    def stored(self, first: date | None, last: date | None) -> Ranking:
        """Return the races from today on, or of a period, best first."""
        refresh(self.app, self.db, self.panel)
        scoring = scoring_of(self.db, self.panel)
        # Other settings give another order, so their cursor is refused.
        scope = ("ranking", *self._where(), scoring.model_dump_json(), first, last)
        period = (first or self.app.now().date(), last)
        limit = self.paging.limit + 1
        found = score_page(self.db, self.panel, period, limit, self.paging.after(scope))
        return self._page(scoring, found, scope)

    def trial(self, scoring: Scoring) -> Ranking:
        """Score the next 500 races with settings that are not saved."""
        team_id = self.panel.team.id
        races = races_between(self.db, team_id, self.app.now().date(), None, MOST)
        scope = ("ranking", *self._where(), scoring.model_dump_json(), "preview")
        after = self.paging.after(scope)
        found = rank(self.app, self.db, self.panel, scoring, races)
        ranked = sorted(found, key=lambda item: item.position.rank)
        rest = [item for item in ranked if after is None or item.position.rank > after.rank]
        return self._page(scoring, rest, scope)

    def _where(self) -> tuple[object, ...]:
        """Tell the cursors of two sections apart. That of a team stays as it was."""
        return (self.panel.id,) if self.panel.section else ()

    def _page(self, scoring: Scoring, rest: list[Scored], scope: tuple[object, ...]) -> Ranking:
        """Return the first races of the rest, and where the next page starts."""
        page = rest[: self.paging.limit]
        more = encode(page[-1].position, scope) if len(rest) > self.paging.limit else None
        return Ranking(scoring=scoring, items=[item.ranked for item in page], next_cursor=more)


def change_scoring(db: Session, panel: Panel, scoring: Scoring) -> None:
    """Check and store new settings."""
    if len({rule.id for rule in scoring.criteria}) != len(scoring.criteria):
        raise ApiError(422, "repeated_criterion", "Há dois critérios com o mesmo nome.")
    # A second click waits for the first and finds its row.
    lock_team(db, panel.team.id)
    keep_scoring(db, panel, scoring)
    db.commit()
