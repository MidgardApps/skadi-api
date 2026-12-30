"""Routes for app admins about the service: its jobs, its calendar, and what admins did."""

from datetime import datetime
from uuid import UUID

from fastapi import APIRouter
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import aliased

from skadi import __version__
from skadi.admin.access import AppAdmin
from skadi.admin.models import AdminAction
from skadi.auth.models import User
from skadi.catalog.models import Race
from skadi.deps import App, Db
from skadi.jobs.models import Job

router = APIRouter(prefix="/api/v1/admin", tags=["admin"])

_MOST = 200


class JobState(BaseModel):
    """One kind of job. Finished ones are kept for two weeks."""

    kind: str
    waiting: int
    # The worker gave up after six attempts.
    failed: int
    last_done_at: datetime | None
    # The kind of the last error, without a value.
    last_error: str | None


class ServiceState(BaseModel):
    """Whether the service does its work."""

    version: str
    # Off means that nobody can sign up without an invitation.
    registration_open: bool
    # Whether the worker reads public lists of results.
    results_fetch: bool
    races: int
    jobs: list[JobState]


class ActionView(BaseModel):
    """Something that an app admin did."""

    at: datetime
    action: str
    # Empty when the account is gone, or for a command on the server.
    admin: str | None
    user_id: UUID | None
    user: str | None


@router.get("/state")
def service_state(_caller: AppAdmin, app: App, db: Db) -> ServiceState:
    """Count the jobs of each kind."""
    done = Job.status == "done"
    rows = db.execute(
        select(
            Job.kind,
            func.count().filter(Job.status.in_(("queued", "running"))),
            func.count().filter(Job.status == "dead"),
            func.max(Job.created_at).filter(done),
            func.max(Job.last_error).filter(~done),
        )
        .group_by(Job.kind)
        .order_by(Job.kind)
    )
    jobs = [
        JobState(kind=kind, waiting=waiting, failed=failed, last_done_at=last, last_error=error)
        for kind, waiting, failed, last, error in rows
    ]
    races = db.scalar(select(func.count()).select_from(Race).where(Race.source_id.is_not(None)))
    return ServiceState(
        version=__version__,
        registration_open=app.settings.registration_open,
        results_fetch=app.settings.results_fetch,
        races=races or 0,
        jobs=jobs,
    )


@router.get("/actions")
def actions(_caller: AppAdmin, db: Db) -> list[ActionView]:
    """List what app admins and commands on the server did, newest first."""
    admin = aliased(User)
    rows = db.execute(
        select(AdminAction, admin.alias, User.alias)
        .outerjoin(admin, admin.id == AdminAction.admin_id)
        .outerjoin(User, User.id == AdminAction.user_id)
        .order_by(AdminAction.at.desc(), AdminAction.id)
        .limit(_MOST)
    )
    return [
        ActionView(at=row.at, action=row.action, admin=by, user_id=row.user_id, user=about)
        for row, by, about in rows
    ]
