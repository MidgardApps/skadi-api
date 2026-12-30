"""The routes that say how to read an uploaded list."""

from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel

from skadi.deps import App, Db
from skadi.errors import ApiError
from skadi.lists.layout import LayoutQuestion
from skadi.lists.roles import ColumnRoles
from skadi.llm.layouts import look_up
from skadi.teams.access import Lead

router = APIRouter(prefix="/api/v1/teams/{team_id}/results", tags=["results"])


class LayoutState(BaseModel):
    """What is known about a list. While it is `waiting`, ask again in some seconds."""

    state: Literal["waiting", "known", "failed"]
    columns: ColumnRoles | None


@router.post("/layouts")
def layouts(body: LayoutQuestion, _access: Lead, app: App, db: Db) -> LayoutState:
    """Say which column holds what. The browser sends titles and masked values, never the list.

    The worker asks the model, so the first answer about a new kind of list is `waiting`.
    """
    state, columns = look_up(app, db, body)
    db.commit()
    return LayoutState.model_validate({"state": state, "columns": columns})


@router.post("/layout", deprecated=True)
def layout(body: LayoutQuestion, _access: Lead, app: App, db: Db) -> ColumnRoles:
    """Answer only when the list is known. Use `POST /results/layouts`, which says when to wait."""
    _, columns = look_up(app, db, body)
    db.commit()
    if columns is None:
        raise ApiError(503, "layout_unknown", "Não foi possível perceber as colunas da lista.")
    return columns
