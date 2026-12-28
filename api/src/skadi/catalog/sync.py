"""Copy what changed in the calendar."""

from datetime import datetime, timedelta
from uuid import UUID

from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from skadi.catalog import source
from skadi.catalog.client import SourceMissing
from skadi.catalog.merge import MergeDeferred, merge
from skadi.catalog.models import Race, RaceChange, Watermark
from skadi.deps import Context
from skadi.jobs.alive import beat
from skadi.logging import log
from skadi.notices.news import tell_change

# The calendar can publish a change with a time that is already in the past.
_OVERLAP = timedelta(hours=1)
# A merge that cannot run holds the change feed at its place, but not for ever.
_HOLD = timedelta(days=7)
# How far the daily review sets the change feed back.
_REPEAT = timedelta(days=1)


def refresh(app: Context, db: Session, _payload: dict[str, str]) -> None:
    """Read the races that changed since the last time, then the change feed."""
    started = app.now()
    since = _read_until(db, "races")
    count = 0
    for ident in source.listed_ids(app.fetch, since):
        count += _copy(app, db, ident)
        beat()
    _mark(db, "races", started)
    # A merge that has to wait rolls back, and it must not take this with it.
    db.commit()
    # The first copy is not news.
    news = _read_changes(app, db, started)
    log("catalog refreshed", count=count, kind=str(news))


def review(app: Context, db: Session, _payload: dict[str, str]) -> None:
    """Compare the full list with the copy. It finds what an earlier read missed."""
    _repeat_changes(db)
    _follow_stored_merges(app, db)
    listed = set(source.listed_ids(app.fetch, None))
    if not listed:
        return
    for ident in listed:
        _copy(app, db, ident)
        beat()
    live = (Race.source_id.is_not(None), Race.withdrawn.is_(False))
    stale = (*live, Race.source_id.not_in(listed))
    total = db.scalar(select(func.count()).where(*live)) or 0
    gone = db.scalar(select(func.count()).where(*stale)) or 0
    # A listing that lacks most of the calendar is a fault of the calendar, not a cleanup.
    if gone * 2 > total:
        log("catalog review skipped", count=gone, kind="most of the calendar is missing")
        return
    db.execute(update(Race).where(*stale).values(withdrawn=True, updated_at=app.now()))


def _repeat_changes(db: Session) -> None:
    """Let the next read of the change feed go by time, over the last day.

    A calendar restored from a backup counts again from an older number. New entries would then
    come before the stored cursor, and nobody would see them.
    """
    mark = db.get(Watermark, "changes")
    if mark is not None:
        mark.read_until, mark.cursor = mark.read_until - _REPEAT, ""


def _follow_stored_merges(app: Context, db: Session) -> None:
    """Apply the merges that an older copy stored and did not follow."""
    rows = db.execute(
        select(RaceChange, Race.source_id)
        .join(Race, Race.id == RaceChange.race_id)
        .where(RaceChange.kind == "merged", Race.source_id.is_not(None))
    ).all()
    for row, event_id in rows:
        try:
            old = UUID(row.old_value)
        except ValueError:
            continue
        if db.scalar(select(Race.id).where(Race.source_id == old)) is None:
            continue
        stored = source.Change(
            id=row.id,
            event_id=event_id,
            change_type=row.kind,
            old_value=row.old_value,
            new_value=row.new_value,
            detected_at=row.detected_at,
        )
        _try_merge(app, db, stored)


def _copy(app: Context, db: Session, ident: UUID) -> bool:
    """Copy one race and tell whether anything was written. Each race is kept on its own."""
    try:
        facts = source.read_facts(app.fetch, ident)
    except SourceMissing:
        return False
    race: Race | None = db.scalar(select(Race).where(Race.source_id == ident))
    if race is not None and race.facts == facts and not race.withdrawn:
        return False
    if race is None:
        race = Race(source_id=ident)
        db.add(race)
    race.describe(facts, app.now())
    race.withdrawn = False
    db.commit()
    return True


def _read_until(db: Session, name: str) -> datetime | None:
    """Return the start of the next read."""
    mark = db.get(Watermark, name)
    return mark.read_until - _OVERLAP if mark else None


def _mark(db: Session, name: str, until: datetime, cursor: str = "") -> None:
    """Remember how far a feed was read."""
    db.merge(Watermark(name=name, read_until=until, cursor=cursor))


def _read_changes(app: Context, db: Session, started: datetime) -> int:
    """Keep the news since the last read, and remember the place. Return how many were new."""
    mark = db.get(Watermark, "changes")
    cursor = mark.cursor if mark else ""
    since = _read_until(db, "changes") or started
    count, waiting = 0, list[datetime]()
    for page in source.changes(app.fetch, since, cursor):
        count += _take(app, db, page.items, waiting)
        # The next read starts at the page with the first merge that still has to wait.
        if not any(at > started - _HOLD for at in waiting):
            cursor = page.resume_cursor or ""
    _mark(db, "changes", max(started - _HOLD, min([started, *waiting])), cursor)
    return count


def _take(app: Context, db: Session, items: list[source.Change], waiting: list[datetime]) -> int:
    """Keep one page of news. Return how many were new, and add the times of what waits."""
    count = 0
    for change in items:
        if change.change_type != "merged":
            count += _keep(app, db, change)
            continue
        written = _try_merge(app, db, change)
        if written is None:
            waiting.append(change.detected_at)
        else:
            count += written
    return count


def _try_merge(app: Context, db: Session, change: source.Change) -> bool | None:
    """Apply a merge apart from the work before it. None means that it has to wait."""
    db.commit()
    try:
        return merge(app, db, change)
    except MergeDeferred as reason:
        log("merge deferred", kind=str(reason))
        return None


def _keep(app: Context, db: Session, change: source.Change) -> bool:
    """Keep one entry of the feed unless it is known, and tell the athletes."""
    race_id = db.scalar(select(Race.id).where(Race.source_id == change.event_id))
    if race_id is None:
        return False
    row = insert(RaceChange).values(
        id=change.id,
        race_id=race_id,
        kind=change.change_type,
        old_value=change.old_value,
        new_value=change.new_value,
        detected_at=change.detected_at,
    )
    added = db.scalar(row.on_conflict_do_nothing().returning(RaceChange.id))
    if added is None:
        return False
    tell_change(app, db, race_id, change.change_type, change.id)
    return True
