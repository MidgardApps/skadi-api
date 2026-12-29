"""Routes for the owner of a team: pass it on, or delete it."""

from uuid import UUID

from fastapi import APIRouter
from sqlalchemy import select

from skadi.auth import factor
from skadi.auth.schemas import Identity
from skadi.auth.throttle import LOGIN_PAIR, spend
from skadi.deps import App, Db
from skadi.errors import ApiError
from skadi.fields import Body, Code, Secret
from skadi.refunds.keep import drop_documents, refunds_of
from skadi.teams.access import Access, Owner, owner_only
from skadi.teams.models import Membership
from skadi.teams.queries import lock_team
from skadi.vault.drops import drop
from skadi.vault.models import Envelope

router = APIRouter(prefix="/api/v1/teams/{team_id}", tags=["teams"])


class NewOwner(Body):
    """The admin who gets the team. An owner with a second factor adds the password and a code."""

    user_id: UUID
    password: Secret | None = None
    code: Code | None = None


def _lock(db: Db, access: Access) -> None:
    """Lock the team, and check that nobody passed it on in the meantime."""
    lock_team(db, access.team.id)
    db.refresh(access.team)
    if access.team.owner_id != access.user.id:
        raise owner_only()


@router.put("/owner", status_code=204)
def pass_on(body: NewOwner, access: Owner, app: App, db: Db) -> None:
    """Give the team to another admin."""
    if factor.is_on(db, access.user.id):
        spend(app, db, LOGIN_PAIR, str(access.user.id))
        factor.check_identity(app, db, access.user, body.password or "", body.code)
    _lock(db, access)
    row = db.get(Membership, (access.team.id, body.user_id), populate_existing=True)
    if row is None or row.role != "admin":
        raise ApiError(422, "not_an_admin", "O novo dono tem de ser administrador da equipa.")
    access.team.owner_id = body.user_id
    db.commit()


@router.post("/delete", status_code=204)
def delete_team(body: Identity, access: Owner, app: App, db: Db) -> None:
    """Delete the team with everything in it. The log of each athlete keeps the end of a share."""
    spend(app, db, LOGIN_PAIR, str(access.user.id))
    factor.check_identity(app, db, access.user, body.password, body.code)
    _lock(db, access)
    shared = db.scalars(select(Envelope).where(Envelope.team_id == access.team.id))
    drop(app, db, shared.all(), "revoked", access.user.id)
    drop_documents(app, db, refunds_of(db, access.team.id), "revoked", access.user.id)
    db.delete(access.team)
    db.commit()
