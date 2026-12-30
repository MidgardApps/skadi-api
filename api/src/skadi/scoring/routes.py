"""Routes of the score. Only admins see how races are ranked, each one for what they lead."""

from datetime import date
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends

from skadi.auth.caller import Caller
from skadi.deps import App, Db
from skadi.paging import Paging
from skadi.scoring.paged import Ranking, Reader, change_scoring
from skadi.scoring.presets import presets
from skadi.scoring.rules import Scoring
from skadi.scoring.saved import Panel, scoring_of
from skadi.teams.access import Admin, Lead
from skadi.teams.queries import get_section

router = APIRouter(prefix="/api/v1", tags=["scoring"])


def whole_team(access: Admin) -> Panel:
    """Let the admins of the team rank for all of it."""
    return Panel(access.team)


def one_section(section_id: UUID, access: Lead, db: Db) -> Panel:
    """Let the admins of a section rank for it."""
    section = get_section(db, access.team.id, section_id)
    access.require(section.id)
    return Panel(access.team, section)


TeamPanel = Annotated[Panel, Depends(whole_team)]
SectionPanel = Annotated[Panel, Depends(one_section)]


@router.get("/scoring/presets")
def list_presets(_caller: Caller) -> list[Scoring]:
    """List the starting points."""
    return presets()


@router.get("/teams/{team_id}/scoring")
def get_scoring(panel: TeamPanel, db: Db) -> Scoring:
    """Return how the team ranks races. A new section starts with this."""
    return scoring_of(db, panel)


@router.put("/teams/{team_id}/scoring")
def put_scoring(body: Scoring, panel: TeamPanel, db: Db) -> Scoring:
    """Change how the team ranks races. The sections keep their own settings."""
    change_scoring(db, panel, body)
    return body


@router.get("/teams/{team_id}/ranking")
def ranking(
    panel: TeamPanel,
    app: App,
    db: Db,
    paging: Paging,
    first: date | None = None,
    last: date | None = None,
) -> Ranking:
    """Return the races from today on, or of a period, best first, a page at a time."""
    return Reader(app, db, panel, paging).stored(first, last)


@router.post("/teams/{team_id}/ranking/preview")
def preview(body: Scoring, panel: TeamPanel, app: App, db: Db, paging: Paging) -> Ranking:
    """Score the next 500 races with settings that are not saved, a page at a time."""
    return Reader(app, db, panel, paging).trial(body)


@router.get("/teams/{team_id}/sections/{section_id}/scoring")
def get_section_scoring(panel: SectionPanel, db: Db) -> Scoring:
    """Return how a section ranks races."""
    return scoring_of(db, panel)


@router.put("/teams/{team_id}/sections/{section_id}/scoring")
def put_section_scoring(body: Scoring, panel: SectionPanel, db: Db) -> Scoring:
    """Change how a section ranks races."""
    change_scoring(db, panel, body)
    return body


@router.get("/teams/{team_id}/sections/{section_id}/ranking")
def section_ranking(
    panel: SectionPanel,
    app: App,
    db: Db,
    paging: Paging,
    first: date | None = None,
    last: date | None = None,
) -> Ranking:
    """Return the races from today on, or of a period, as a section ranks them.

    Only the votes of its members count, and the races chosen for other sections do not clash.
    """
    return Reader(app, db, panel, paging).stored(first, last)


@router.post("/teams/{team_id}/sections/{section_id}/ranking/preview")
def section_preview(
    body: Scoring, panel: SectionPanel, app: App, db: Db, paging: Paging
) -> Ranking:
    """Score the next 500 races for a section with settings that are not saved."""
    return Reader(app, db, panel, paging).trial(body)
