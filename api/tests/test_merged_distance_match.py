"""A merge when the copies of the events are missing or stored, and how distances match."""

import json
from uuid import uuid4

from calendar_kit import make_distance, make_facts
from skadi.catalog.merge_twins import published, twins


def test_distances_without_a_name_are_matched_by_length() -> None:
    """The same length within half a kilometre or five percent, else nothing."""
    old, new = make_facts(), make_facts()
    new.distances = [
        make_distance(25.4, "Maratona"),
        make_distance(12.9, "Curta"),
        make_distance(60.0, "Ultra"),
    ]
    found = twins(old, new, {})
    longest, short = old.distances
    assert found[longest.id] == new.distances[0].id
    assert found[short.id] is None
    renamed = make_facts()
    renamed.distances = [make_distance(12.2, "Rápida")]
    assert twins(old, renamed, {})[short.id] == renamed.distances[0].id


def test_the_calendar_decides_which_distance_stands_for_another() -> None:
    """Its answer wins over the name and the length, unless the distance no longer exists."""
    old, new = make_facts(), make_facts()
    longest, short = old.distances
    corrected = make_distance(31.0, "Trail da Lua")
    new.distances.append(corrected)
    told = {longest.id: corrected.id, short.id: uuid4()}
    found = twins(old, new, told)
    assert found[longest.id] == corrected.id
    assert found[short.id] == new.distances[1].id


def test_a_change_without_a_map_of_distances_is_read_as_silent() -> None:
    """Older entries of the feed hold no text, or only an id."""
    gone, kept = uuid4(), uuid4()
    text = json.dumps({"event_id": str(uuid4()), "distances": {str(gone): str(kept)}})
    assert published(text) == {gone: kept}
    for silent in ("", str(kept), '{"distances": 3}', "[]"):
        assert not published(silent)
