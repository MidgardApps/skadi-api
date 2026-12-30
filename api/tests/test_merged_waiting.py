"""A merge that cannot run yet is read again, and takes nothing with it."""

import json
from datetime import timedelta
from uuid import UUID, uuid4

import pytest
from sqlalchemy import select

from calendar_kit import make_distance, make_facts
from merge_kit import id_of, source_of
from scene import Scene
from season import rows
from skadi.catalog import merge as merging
from skadi.catalog.facts import Facts
from skadi.catalog.models import RaceChange, Watermark


def _mark(scene: Scene) -> Watermark:
    """Return how far the change feed was read."""
    with scene.town.app.sessions() as db:
        return db.get_one(Watermark, "changes")


def _merge_later(scene: Scene, kept: Facts | None = None) -> UUID:
    """Publish a merge into an event that the calendar does not show yet, or that it shows."""
    town, keep = scene.town, uuid4()
    if kept is not None:
        town.world.calendar.put(kept, town.world.now, keep)
    town.world.calendar.merge(source_of(town, id_of(scene.race)), keep, town.world.now)
    town.sync()
    return keep


def test_a_merge_waits_longer_than_the_overlap(scene: Scene) -> None:
    """Hours later the kept event appears, and the race of the team follows it."""
    town = scene.town
    keep = _merge_later(scene)
    town.pass_time(hours=5)
    town.sync()
    town.world.calendar.put(make_facts("Trail da Serra 2"), town.world.now, keep)
    town.sync()
    assert source_of(town, id_of(scene.race)) == keep


def test_a_merge_does_not_hold_the_feed_for_ever(scene: Scene) -> None:
    """After a week the feed moves on."""
    town = scene.town
    _merge_later(scene)
    town.pass_time(days=9)
    town.sync()
    # Seven days for the merge. The review adds one day if it runs after the read.
    late = town.world.now - _mark(scene).read_until
    assert late in {timedelta(days=7), timedelta(days=8)}
    town.sync()
    assert _mark(scene).read_until == town.world.now


def test_news_before_a_waiting_merge_are_kept(
    scene: Scene, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A merge that cannot lock rolls back its own work alone."""
    town = scene.town
    event = source_of(town, id_of(scene.race))
    town.world.calendar.report(event, "price_changed", town.world.now, "20", "18")
    monkeypatch.setattr(merging, "lock_rows", lambda _db, _ids: False)
    _merge_later(scene, make_facts("Trail da Serra 2"))
    with town.app.sessions() as db:
        assert db.scalars(select(RaceChange.kind)).all() == ["price_changed"]
    assert source_of(town, id_of(scene.race)) == event


def test_an_enrollment_follows_the_distance_that_the_calendar_names(scene: Scene) -> None:
    """The kept event corrected the length and the name, so only the calendar can tell."""
    town = scene.town
    old = source_of(town, id_of(scene.race))
    facts = make_facts("Trail da Serra 2")
    facts.distances = [make_distance(31.0, "Trail da Lua")]
    keep = town.world.calendar.put(facts, town.world.now)
    pairs = {
        str(item.id): str(facts.distances[0].id)
        for item in town.world.calendar.races[old].distances
    }
    told = json.dumps({"event_id": str(keep), "distances": pairs})
    town.world.calendar.merge(old, keep, town.world.now, told)
    town.sync()
    row = rows(scene.admin.person, scene.race)["Rui"]
    assert row.distance_name == "Trail da Lua"


def test_the_cursor_stays_before_a_merge_that_waits(scene: Scene) -> None:
    """News after the merge are read again until it runs, and then the place moves on."""
    town = scene.town
    event = source_of(town, id_of(scene.race))
    town.world.calendar.report(event, "price_changed", town.world.now, "20", "18")
    town.sync()
    before = _mark(scene).cursor
    keep = _merge_later(scene)
    assert _mark(scene).cursor == before != ""
    town.world.calendar.put(make_facts("Trail da Serra 2"), town.world.now, keep)
    town.sync()
    assert source_of(town, id_of(scene.race)) == keep
    assert _mark(scene).cursor != before
