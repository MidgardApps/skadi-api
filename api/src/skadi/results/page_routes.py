"""Routes for an athlete who gives the page with the own result."""

from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter
from pydantic import BaseModel, Field

from skadi.auth.throttle import RESULT_PAGE, spend
from skadi.deps import App, Db
from skadi.errors import ApiError
from skadi.fields import Body, Line
from skadi.jobs.queue import enqueue
from skadi.lists.pages import is_open
from skadi.results.entry import Link
from skadi.results.models import ResultPage
from skadi.results.pages import names_of, result_of, state_of
from skadi.results.routes import finished_race
from skadi.teams.access import Member
from skadi.teams.queries import lock_team

router = APIRouter(
    prefix="/api/v1/teams/{team_id}/races/{race_id}/results/me/page", tags=["results"]
)


class PageBody(Body):
    """A public page that has the result, and what the athlete ran."""

    address: Link
    # How the page writes the name. Without it, the names of the profile count.
    name: Line | None = None
    distance_name: Annotated[str, Field(max_length=120)] = ""
    distance_km: Annotated[float, Field(gt=0, le=1000)]
    elevation_gain_m: Annotated[int, Field(ge=0, le=30_000)] | None = None


class PageState(BaseModel):
    """What became of a page."""

    address: str
    # waiting, found, not_found, refused, unreadable, or unreachable. `found` means that there is a
    # result to confirm.
    state: str
    asked_at: datetime


def _shown(row: ResultPage, now: datetime) -> PageState:
    """Describe a page to its athlete."""
    return PageState(address=row.address, state=state_of(row, now), asked_at=row.asked_at)


@router.put("", status_code=202)
def ask_page(race_id: UUID, body: PageBody, access: Member, app: App, db: Db) -> PageState:
    """Let the worker read one page and look for the caller in it. Nothing else is opened."""
    if not app.settings.results_fetch:
        raise ApiError(409, "pages_off", "Este servidor não lê páginas. Escreve o resultado.")
    if not is_open(body.address):
        title = "Este site não deixa ler as suas páginas. Escreve o resultado."
        raise ApiError(422, "site_refused", title)
    spend(app, db, RESULT_PAGE, str(access.user.id))
    lock_team(db, access.team.id)
    race = finished_race(app, db, access.team.id, race_id)
    if result_of(db, access.team.id, race.id, access.user.id) is not None:
        raise ApiError(409, "has_result", "Já tens um resultado nesta prova. Apaga-o primeiro.")
    if body.name is None and not names_of(db, access.user.id):
        raise ApiError(422, "name_needed", "Escreve o teu nome como está na página.")
    now = app.now()
    row = db.merge(
        ResultPage(
            team_id=access.team.id,
            user_id=access.user.id,
            race_id=race.id,
            state="waiting",
            asked_at=now,
            **body.model_dump(),
        )
    )
    people = {"team": str(row.team_id), "user": str(row.user_id), "race": str(row.race_id)}
    enqueue(db, now, "result_page", people)
    db.commit()
    return _shown(row, now)


@router.get("")
def page_state(race_id: UUID, access: Member, app: App, db: Db) -> PageState | None:
    """Return what became of the last page, or nothing when there is none."""
    row = db.get(ResultPage, (access.team.id, access.user.id, race_id))
    return _shown(row, app.now()) if row else None
