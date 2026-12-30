"""Keep the entries of a race apart when a section goes away, or when two races become one."""

from collections.abc import Sequence
from itertools import groupby
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from skadi.catalog.merge_twins import Twins
from skadi.deps import Context
from skadi.season.joined import join_entries, loser_of, mapped
from skadi.season.models import Enrollment, TeamRace
from skadi.vault.audit import lock_athletes
from skadi.vault.drops import close
from skadi.vault.ending import follow


def enroll_once(app: Context, db: Session, entry_ids: Sequence[UUID]) -> None:
    """Let nobody go to a race with two entries. The better enrollment stays."""
    rows = db.scalars(
        select(Enrollment)
        .where(Enrollment.team_race_id.in_(entry_ids), Enrollment.status != "cancelled")
        .order_by(Enrollment.user_id, Enrollment.id)
    )
    kept: dict[UUID, Enrollment] = {}
    for row in rows.all():
        other = kept.get(row.user_id)
        kept[row.user_id] = row
        if other is not None:
            loser = loser_of(row, other)
            kept[row.user_id] = other if loser is row else row
            close(app, db, loser.id, "merged", None)
            db.delete(loser)
    db.flush()


def _whole(entries: Sequence[TeamRace]) -> bool:
    """Tell whether several entries become the one of the whole team. It shuts nobody out."""
    return len(entries) > 1 and any(entry.section_id is None for entry in entries)


def _bring(entry: TeamRace, race_id: UUID, mapping: Twins) -> None:
    """Move an entry to the race that survives."""
    if entry.race_id != race_id:
        entry.race_id, entry.distance_ids = race_id, mapped(entry.distance_ids, mapping)


def settle_entries(
    app: Context, db: Session, entries: Sequence[TeamRace], race_id: UUID, mapping: Twins
) -> list[UUID]:
    """Bring the entries of one team to a race, one for each section. Return the ones that stay."""
    whole = _whole(entries)
    stay: dict[UUID | None, TeamRace] = {}
    for entry in entries:
        first = stay.setdefault(None if whole else entry.section_id, entry)
        if first is entry:
            _bring(entry, race_id, mapping)
        else:
            join_entries(app, db, entry, first, mapping if entry.race_id != race_id else {})
    if whole:
        stay[None].section_id = None
    db.flush()
    ids = [entry.id for entry in stay.values()]
    enroll_once(app, db, ids)
    for entry in stay.values():
        follow(app, db, entry)
    return ids


def _race_of(entry: TeamRace) -> UUID:
    """Return the race of an entry."""
    return entry.race_id


def leave_section(app: Context, db: Session, team_id: UUID, section_id: UUID) -> None:
    """Give the races of a section that goes away to the whole team.

    Another section may have the same race. Then an entry with which nobody goes is deleted, and
    one with athletes becomes the entry of the whole team, together with those of the others.
    """
    races = select(TeamRace.race_id).where(TeamRace.section_id == section_id)
    rows = db.scalars(
        select(TeamRace)
        .where(TeamRace.team_id == team_id, TeamRace.race_id.in_(races))
        .order_by(TeamRace.race_id, TeamRace.created_at, TeamRace.id)
    ).all()
    lock_athletes(db, _runners(db, [row.id for row in rows]))
    for race_id, group in groupby(rows, key=_race_of):
        shared = list(group)
        (leaving,) = [row for row in shared if row.section_id == section_id]
        if len(shared) > 1 and not _runners(db, [leaving.id]):
            db.delete(leaving)
        else:
            leaving.section_id = None
            settle_entries(app, db, shared, race_id, {})
    db.flush()


def _runners(db: Session, entry_ids: Sequence[UUID]) -> set[UUID]:
    """Return who goes with one of these entries."""
    found = select(Enrollment.user_id).where(
        Enrollment.team_race_id.in_(entry_ids), Enrollment.status != "cancelled"
    )
    return set(db.scalars(found))
