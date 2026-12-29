"""Routes of the score."""

from datetime import date

from fastapi import APIRouter
from pydantic import BaseModel

from skadi.auth.caller import Caller
from skadi.catalog.queries import races_between
from skadi.deps import App, Db
from skadi.errors import ApiError
from skadi.paging import MOST, Paging, encode
from skadi.scoring.models import TeamScoring
from skadi.scoring.presets import presets
from skadi.scoring.ranked import Ranked, Scored, rank, scoring_of
from skadi.scoring.rules import Scoring
from skadi.scoring.stored import refresh, score_page
from skadi.teams.access import Admin, Member
from skadi.teams.queries import lock_team

router = APIRouter(prefix="/api/v1", tags=["scoring"])


class Ranking(BaseModel):
    """The settings and the scores that follow from them."""

    scoring: Scoring
    items: list[Ranked]
    # Where the next page starts, or nothing on the last page.
    next_cursor: str | None = None


@router.get("/scoring/presets")
def list_presets(_caller: Caller) -> list[Scoring]:
    """List the starting points."""
    return presets()


@router.get("/teams/{team_id}/scoring")
def get_scoring(access: Member, db: Db) -> Scoring:
    """Return how the team ranks races."""
    return scoring_of(db, access.team.id)


@router.put("/teams/{team_id}/scoring")
def put_scoring(body: Scoring, access: Admin, db: Db) -> Scoring:
    """Change how the team ranks races."""
    if len({rule.id for rule in body.criteria}) != len(body.criteria):
        raise ApiError(422, "repeated_criterion", "Há dois critérios com o mesmo nome.")
    # A second click waits for the first and finds its row.
    lock_team(db, access.team.id)
    db.merge(TeamScoring(team_id=access.team.id, document=body.model_dump_json()))
    db.commit()
    return body


@router.get("/teams/{team_id}/ranking")
def ranking(
    access: Member,
    app: App,
    db: Db,
    paging: Paging,
    first: date | None = None,
    last: date | None = None,
) -> Ranking:
    """Return the races from today on, or of a period, best first, a page at a time."""
    team = access.team
    refresh(app, db, team)
    scoring = scoring_of(db, team.id)
    # Other settings give another order, so their cursor is refused.
    scope = ("ranking", scoring.model_dump_json(), first, last)
    period = (first or app.now().date(), last)
    found = score_page(db, team.id, period, paging.limit + 1, paging.after(scope))
    return _page(scoring, found, paging.limit, scope)


@router.post("/teams/{team_id}/ranking/preview")
def preview(body: Scoring, access: Admin, app: App, db: Db, paging: Paging) -> Ranking:
    """Score the next 500 races with settings that are not saved, a page at a time."""
    races = races_between(db, access.team.id, app.now().date(), None, MOST)
    scope = ("ranking", body.model_dump_json(), "preview")
    after = paging.after(scope)
    ranked = sorted(rank(app, db, access.team, body, races), key=lambda item: item.position.rank)
    rest = [item for item in ranked if after is None or item.position.rank > after.rank]
    return _page(body, rest, paging.limit, scope)


def _page(scoring: Scoring, rest: list[Scored], limit: int, scope: tuple[object, ...]) -> Ranking:
    """Return the first races of the rest, and where the next page starts."""
    page = rest[:limit]
    more = encode(page[-1].position, scope) if len(rest) > limit else None
    return Ranking(scoring=scoring, items=[item.ranked for item in page], next_cursor=more)
