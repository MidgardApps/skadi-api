"""What the API says about a refund."""

from collections.abc import Iterable
from datetime import datetime
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from skadi.auth.models import User
from skadi.catalog.models import Race
from skadi.refunds.models import Refund, RefundDocument


class RefundView(BaseModel):
    """A request, without the account number, which only an admin can open."""

    id: UUID
    team_id: UUID
    race_id: UUID
    race_name: str
    user_id: UUID
    alias: str
    amount_cents: int
    state: Annotated[
        str, Field(description="requested, approved, paid, or refused. More can come.")
    ]
    # Why the team refused.
    reason: str
    created_at: datetime
    closed_at: datetime | None
    # What the sealed document holds, and when it is deleted. Empty when there is none.
    fields: list[str]
    document_until: datetime | None


def refund_views(db: Session, refunds: Iterable[Refund]) -> list[RefundView]:
    """Describe requests, latest first."""
    ids = [row.id for row in refunds]
    rows = db.execute(
        select(Refund, Race, User, RefundDocument)
        .join(Race, Race.id == Refund.race_id)
        .join(User, User.id == Refund.user_id)
        .outerjoin(RefundDocument, RefundDocument.refund_id == Refund.id)
        .where(Refund.id.in_(ids))
        .order_by(Refund.created_at.desc(), Refund.id)
    )
    return [
        RefundView(
            id=row.id,
            team_id=row.team_id,
            race_id=row.race_id,
            race_name=race.facts.name,
            user_id=user.id,
            alias=user.alias,
            amount_cents=row.amount_cents,
            state=row.state,
            reason=row.reason,
            created_at=row.created_at,
            closed_at=row.closed_at,
            fields=document.fields if document else [],
            document_until=document.delete_at if document else None,
        )
        for row, race, user, document in rows
    ]
