"""Routes for admins: the enrollments of the team and their costs."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter
from pydantic import BaseModel, Field
from sqlalchemy import select

from skadi.auth.models import User
from skadi.catalog.models import Race
from skadi.deps import App, Db
from skadi.fields import Body
from skadi.season.choice import EntryId, led_entry
from skadi.season.ledger import share_cost
from skadi.season.models import Enrollment
from skadi.season.progress import move
from skadi.season.queries import get_enrollment, people
from skadi.season.views import EnrollmentView, Payment, Status, enrollment_view
from skadi.teams.access import Lead
from skadi.teams.queries import lock_team
from skadi.vault.audit import lock_athletes
from skadi.vault.sharing import sharing_of

router = APIRouter(prefix="/api/v1/teams/{team_id}", tags=["season"])

Cents = Annotated[int, Field(ge=0, le=10_000_000)]


class EnrollmentChange(BaseModel, extra="forbid"):
    """Only the fields that are sent change. An empty price or share goes back to the rule."""

    status: Status | None = None
    payment: Payment | None = None
    actual_price_cents: Cents | None = None
    team_share_cents: Cents | None = None
    bib: Annotated[str, Field(max_length=12)] | None = None


class Progress(Body):
    """Move several enrollments at once."""

    enrollment_ids: Annotated[list[UUID], Field(min_length=1, max_length=200)]
    status: Status


@router.get("/season/{race_id}/enrollments")
def enrollments(
    race_id: UUID, access: Lead, app: App, db: Db, entry_id: EntryId = None
) -> list[EnrollmentView]:
    """List everybody who signed up for a race."""
    entry, race = led_entry(db, access, race_id, entry_id)
    facts, now = race.facts, app.now()
    rows = people(db, [entry.id])
    sharing = sharing_of(db, [row.id for row, _ in rows])
    return [enrollment_view(row, user, facts, now, sharing) for row, user in rows]


@router.patch("/enrollments/{enrollment_id}")
def change(
    enrollment_id: UUID, body: EnrollmentChange, access: Lead, app: App, db: Db
) -> EnrollmentView:
    """Change the state, the costs, or the bib number."""
    lock_team(db, access.team.id)
    row, entry = get_enrollment(db, access.team.id, enrollment_id)
    access.require(entry.section_id)
    race, sent = db.get_one(Race, entry.race_id), body.model_fields_set
    if body.status is not None:
        move(app, db, access, race, row, body.status)
    if "actual_price_cents" in sent:
        row.actual_price_cents = body.actual_price_cents
    if "team_share_cents" in sent:
        row.team_share_fixed = body.team_share_cents is not None
        row.team_share_cents = body.team_share_cents or 0
    if "bib" in sent:
        row.bib = body.bib or None
    row.payment = body.payment or row.payment
    share_cost(row, entry)
    db.commit()
    sharing = sharing_of(db, [row.id])
    return enrollment_view(row, db.get_one(User, row.user_id), race.facts, app.now(), sharing)


@router.post("/enrollments/progress", status_code=204)
def progress(body: Progress, access: Lead, app: App, db: Db) -> None:
    """Move several enrollments, or none of them when one cannot move."""
    lock_team(db, access.team.id)
    athletes = select(Enrollment.user_id).where(Enrollment.id.in_(body.enrollment_ids))
    # The enrollments come in the order of their own ids, which is not the one of the athletes.
    lock_athletes(db, db.scalars(athletes).all())
    for enrollment_id in sorted(set(body.enrollment_ids)):
        row, entry = get_enrollment(db, access.team.id, enrollment_id)
        access.require(entry.section_id)
        move(app, db, access, db.get_one(Race, entry.race_id), row, body.status)
        share_cost(row, entry)
    db.commit()
