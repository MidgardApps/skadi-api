"""The change feed is read on from the place where the last read stopped."""

from datetime import timedelta
from uuid import UUID

from sqlalchemy import func, select

from calendar_kit import make_facts
from kit import START, Town
from skadi.catalog.models import RaceChange, Watermark


def _kept(town: Town) -> int:
    """Count the news that were kept."""
    with town.app.sessions() as db:
        return db.scalar(select(func.count()).select_from(RaceChange)) or 0


def _cursor(town: Town) -> str:
    """Return the place that the last read stored."""
    with town.app.sessions() as db:
        return db.get_one(Watermark, "changes").cursor


def _started(town: Town) -> UUID:
    """Publish a race with one entry of news, and read both."""
    calendar = town.world.calendar
    ident = calendar.put(make_facts(), START)
    town.work()
    calendar.report(ident, "gpx_added", town.world.now)
    town.sync()
    assert _kept(town) == 1
    calendar.feed_reads.clear()
    return ident


def test_the_next_read_continues_at_the_cursor(town: Town) -> None:
    """Only the cursor is sent, so no clock decides what is new."""
    ident = _started(town)
    calendar = town.world.calendar
    # Later in the feed with a time that a read by time would not reach.
    calendar.report(ident, "price_changed", town.world.now - timedelta(days=2))
    town.sync()
    assert calendar.feed_reads == [{"limit": "100", "cursor": "1"}]
    assert _kept(town) == 2
    assert _cursor(town) == "2"


def test_a_refused_cursor_falls_back_to_the_time(town: Town) -> None:
    """A calendar of an older release does not know a cursor alone."""
    ident = _started(town)
    calendar = town.world.calendar
    calendar.refuses_lone_cursor = True
    calendar.report(ident, "price_changed", town.world.now)
    town.sync()
    assert ["since" in read for read in calendar.feed_reads] == [False, True, True]
    assert _kept(town) == 2
    calendar.refuses_lone_cursor = False
    calendar.feed_reads.clear()
    town.sync()
    assert [read.get("cursor") for read in calendar.feed_reads] == ["2"]


def test_without_a_stored_cursor_the_read_goes_by_time(town: Town) -> None:
    """The column is empty after the upgrade."""
    ident = _started(town)
    with town.app.sessions() as db:
        db.get_one(Watermark, "changes").cursor = ""
        db.commit()
    town.world.calendar.report(ident, "price_changed", town.world.now)
    town.sync()
    assert "since" in town.world.calendar.feed_reads[0]
    assert _kept(town) == 2


def test_the_daily_review_reads_a_day_by_time(town: Town) -> None:
    """A calendar that was restored from a backup gives old numbers to new entries."""
    ident = _started(town)
    calendar = town.world.calendar
    town.pass_time(hours=6)
    town.work()
    # The backup did not have the entry that was read, so the new one takes its place.
    calendar.news.clear()
    calendar.report(ident, "price_changed", town.world.now)
    town.sync()
    assert _kept(town) == 1
    town.pass_time(hours=23)
    town.work()
    town.sync()
    assert _kept(town) == 2
