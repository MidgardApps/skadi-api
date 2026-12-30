"""Routes of the runs of a league. A device reads the file and sends only what the boards need."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query

from skadi.catalog.queries import get_race
from skadi.deps import App, Db
from skadi.errors import ApiError
from skadi.fields import Body, Line
from skadi.league.keep import add_run, enter_league, get_run, put_race_run, runs_of
from skadi.league.measures import RaceRunBody, TrainingBody, check_measures
from skadi.league.race import check_race
from skadi.league.views import RaceRunView, RunView, race_views, run_views
from skadi.season.queries import sections_of
from skadi.teams.access import Lead, Member
from skadi.teams.queries import lock_team

router = APIRouter(prefix="/api/v1/teams/{team_id}/league", tags=["league"])

Year = Annotated[int, Query(ge=2000, le=2100)]


class HideBody(Body):
    """Why a run does not count. The athlete reads it."""

    reason: Line


@router.get("/runs")
def runs(access: Member, db: Db, year: Year, user_id: UUID | None = None) -> list[RunView]:
    """List the own runs of a year. An admin of the team can read the runs of a member."""
    chosen = user_id or access.user.id
    if chosen != access.user.id:
        access.require(None)
    return run_views(db, runs_of(db, access.team.id, chosen, year))


@router.post("/runs", status_code=201)
def add_training(body: TrainingBody, access: Member, app: App, db: Db) -> RunView:
    """Add a training. It has no map."""
    enter_league(db, access)
    check_measures(body, app.now().date())
    row = add_run(db, app.now(), access, body, body.surface)
    db.commit()
    return run_views(db, [row])[0]


@router.delete("/runs/{run_id}", status_code=204)
def delete_run(run_id: UUID, access: Member, db: Db) -> None:
    """Delete an own run."""
    lock_team(db, access.team.id)
    row = get_run(db, access.team.id, run_id)
    if row.user_id != access.user.id:
        raise ApiError(403, "not_yours", "Só podes apagar as tuas corridas.")
    db.delete(row)
    db.commit()


def _decide(db: Db, access: Lead, run_id: UUID, reason: str | None) -> None:
    """Take a run out of the boards, or put it back."""
    lock_team(db, access.team.id)
    row = get_run(db, access.team.id, run_id)
    access.require_one(sections_of(db, access.team.id, row.race_id) if row.race_id else {None})
    row.hidden_reason = reason
    db.commit()


@router.put("/runs/{run_id}/hidden", status_code=204)
def hide_run(run_id: UUID, body: HideBody, access: Lead, db: Db) -> None:
    """Take an impossible run out of the boards, and tell the athlete why."""
    _decide(db, access, run_id, body.reason)


@router.delete("/runs/{run_id}/hidden", status_code=204)
def show_run(run_id: UUID, access: Lead, db: Db) -> None:
    """Put a run back in the boards."""
    _decide(db, access, run_id, None)


@router.get("/races/{race_id}/runs")
def race_runs(race_id: UUID, access: Member, db: Db) -> list[RaceRunView]:
    """List who brought a map of a race."""
    race = get_race(db, access.team.id, race_id)
    return race_views(db, access.team.id, race.id)


@router.put("/races/{race_id}/me")
def put_own_race(race_id: UUID, body: RaceRunBody, access: Member, app: App, db: Db) -> RunView:
    """Add or replace the own run in a race, with its map."""
    enter_league(db, access)
    check_measures(body, app.now().date())
    surface, course_m = check_race(db, access.team.id, race_id, access.user.id, body)
    row = put_race_run(db, app.now(), access, race_id, body, surface)
    row.course_m = course_m
    db.commit()
    return run_views(db, [row])[0]
