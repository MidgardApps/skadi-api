"""Routes of the names that athletes use in result lists."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter
from pydantic import BaseModel, Field
from sqlalchemy import delete, select

from skadi.auth.caller import Caller
from skadi.deps import Db
from skadi.fields import Body, Line
from skadi.results.models import ResultName
from skadi.season.choice import EntryId, led_entry
from skadi.season.queries import people
from skadi.teams.access import Lead
from skadi.vault.audit import lock_athlete

router = APIRouter(prefix="/api/v1", tags=["results"])


class Names(Body):
    """Names as they appear in public result lists. The athlete decides to share them."""

    names: Annotated[list[Line], Field(max_length=5)]


class Wanted(BaseModel):
    """What a browser needs to find one athlete in a list."""

    user_id: UUID
    alias: str
    names: list[str]
    bib: str | None
    distance_id: UUID | None


@router.get("/me/result-names")
def get_names(caller: Caller, db: Db) -> Names:
    """Return the own names."""
    rows = db.scalars(
        select(ResultName.name)
        .where(ResultName.user_id == caller.user.id)
        .order_by(ResultName.name)
    )
    return Names(names=list(rows))


@router.put("/me/result-names", status_code=204)
def put_names(body: Names, caller: Caller, db: Db) -> None:
    """Replace the own names."""
    # A second click waits for the first and finds its row.
    lock_athlete(db, caller.user.id)
    db.execute(delete(ResultName).where(ResultName.user_id == caller.user.id))
    db.add_all(ResultName(user_id=caller.user.id, name=name) for name in set(body.names))
    db.commit()


@router.get("/teams/{team_id}/season/{race_id}/wanted")
def wanted(race_id: UUID, access: Lead, db: Db, entry_id: EntryId = None) -> list[Wanted]:
    """List who to look for in the results of a race."""
    entry, _ = led_entry(db, access, race_id, entry_id)
    rows = [(row, user) for row, user in people(db, [entry.id]) if row.status != "cancelled"]
    names = db.scalars(select(ResultName).where(ResultName.user_id.in_([u.id for _, u in rows])))
    known = [(item.user_id, item.name) for item in names]
    return [
        Wanted(
            user_id=user.id,
            alias=user.alias,
            names=sorted(name for user_id, name in known if user_id == user.id),
            bib=row.bib,
            distance_id=row.distance_id,
        )
        for row, user in rows
    ]
