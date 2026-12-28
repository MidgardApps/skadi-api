"""The route that says how to read an uploaded list."""

from fastapi import APIRouter

from skadi.deps import App
from skadi.errors import ApiError
from skadi.lists.layout import LayoutQuestion
from skadi.lists.roles import ColumnRoles
from skadi.teams.access import Lead

router = APIRouter(prefix="/api/v1/teams/{team_id}", tags=["results"])


@router.post("/results/layout")
def layout(body: LayoutQuestion, _access: Lead, app: App) -> ColumnRoles:
    """Say which column holds what. The browser sends titles and masked values, never the list."""
    roles = app.lists.ask(body)
    if roles is None:
        raise ApiError(503, "layout_unknown", "Não foi possível perceber as colunas da lista.")
    return roles
