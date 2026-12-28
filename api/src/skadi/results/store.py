"""Write results."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from skadi.results.entry import Entry, check_entry, fill
from skadi.results.models import Result


def store_entry(
    db: Session, now: datetime, race_id: UUID, team_id: UUID, user_id: UUID, entry: Entry
) -> Result:
    """Create or replace the result of one athlete."""
    check_entry(entry)
    row: Result | None = db.scalar(
        select(Result).where(
            Result.team_id == team_id, Result.race_id == race_id, Result.user_id == user_id
        )
    )
    if row is None:
        row = Result(team_id=team_id, race_id=race_id, user_id=user_id, created_at=now)
        db.add(row)
    fill(row, entry)
    return row
