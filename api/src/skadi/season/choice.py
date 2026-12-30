"""Which entry of a race a request is about. Each section of a team can have its own."""

from collections.abc import Callable
from typing import Annotated
from uuid import UUID

from fastapi import Query
from sqlalchemy.orm import Session

from skadi.catalog.models import Race
from skadi.errors import not_found
from skadi.season.models import TeamRace
from skadi.season.queries import entries_of, entry_that_runs
from skadi.teams.access import Access

STAGE = {"dropped": 0, "candidate": 1, "selected": 2}
_HELP = "The entry, when several sections have this race. Without it, the server chooses one."

EntryId = Annotated[UUID | None, Query(description=_HELP)]


def _order(db: Session, access: Access, race_id: UUID) -> Callable[[TeamRace], tuple[object, ...]]:
    """Order entries for somebody: where they go, their sections, the higher stage, the older."""
    own = entry_that_runs(db, access.team.id, race_id, access.user.id)

    def key(row: TeamRace) -> tuple[object, ...]:
        mine = own is not None and row.id == own.id
        place = row.section_id in access.sections
        return not mine, not place, -STAGE[row.stage], row.created_at, row.id

    return key


def asked(rows: list[TeamRace], entry_id: UUID | None) -> list[TeamRace]:
    """Keep the entry that the request names, or all of them when it names none."""
    found = [row for row in rows if entry_id in (None, row.id)]
    if not found:
        raise not_found()
    return found


def shown_entry(
    db: Session, access: Access, race_id: UUID, entry_id: UUID | None
) -> tuple[TeamRace, Race]:
    """Return the entry that a member reads, or signs up for."""
    rows = asked(entries_of(db, access.team.id, race_id), entry_id)
    entry = rows[0] if len(rows) == 1 else min(rows, key=_order(db, access, race_id))
    return entry, db.get_one(Race, race_id)


def led_entry(
    db: Session, access: Access, race_id: UUID, entry_id: UUID | None
) -> tuple[TeamRace, Race]:
    """Return the entry whose people an admin of the team or of its section reads."""
    rows = asked(entries_of(db, access.team.id, race_id), entry_id)
    led = [row for row in rows if access.manages(row.section_id)]
    if not led:
        raise access.refusal()
    entry = led[0] if len(led) == 1 else min(led, key=_order(db, access, race_id))
    return entry, db.get_one(Race, race_id)
