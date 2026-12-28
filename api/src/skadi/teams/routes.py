"""Routes of teams, members, and invitations."""

from uuid import UUID

from fastapi import APIRouter
from pydantic import BaseModel

from skadi.auth.caller import Caller
from skadi.deps import App, Db
from skadi.fields import Body, Latitude, Line, Longitude
from skadi.teams.access import Access, Admin, Member
from skadi.teams.models import Membership, Team

router = APIRouter(prefix="/api/v1", tags=["teams"])


class TeamBody(Body):
    """Name of a team and the place it measures distances from."""

    name: Line
    home_label: Line = "Lisboa"
    home_lat: Latitude = 38.7223
    home_lon: Longitude = -9.1393


class TeamView(BaseModel):
    """A team as its members see it."""

    id: UUID
    name: str
    home_label: str
    home_lat: float
    home_lon: float
    role: str
    owner: bool
    # The sections that the caller leads.
    leads: list[UUID]


def _view(access: Access) -> TeamView:
    """Describe a team to one member."""
    team = access.team
    return TeamView(
        id=team.id,
        name=team.name,
        home_label=team.home_label,
        home_lat=team.home_lat,
        home_lon=team.home_lon,
        role=access.role,
        owner=access.owner,
        leads=sorted(access.leads),
    )


@router.post("/teams", status_code=201)
def create_team(body: TeamBody, caller: Caller, app: App, db: Db) -> TeamView:
    """Create a team with the caller as its admin."""
    now = app.now()
    team = Team(
        name=body.name,
        home_label=body.home_label,
        home_lat=body.home_lat,
        home_lon=body.home_lon,
        created_at=now,
        owner_id=caller.user.id,
    )
    db.add(team)
    db.flush()
    db.add(Membership(team_id=team.id, user_id=caller.user.id, role="admin", joined_at=now))
    db.commit()
    return _view(Access(team, caller.user, "admin", owner=True))


@router.get("/teams/{team_id}")
def get_team(access: Member) -> TeamView:
    """Return a team."""
    return _view(access)


@router.put("/teams/{team_id}")
def change_team(body: TeamBody, access: Admin, db: Db) -> TeamView:
    """Change the name or the home of a team."""
    team = access.team
    team.name, team.home_label = body.name, body.home_label
    team.home_lat, team.home_lon = body.home_lat, body.home_lon
    db.commit()
    return _view(access)
