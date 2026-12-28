"""The length of a list, which says who can be in it."""

from skadi.catalog.distances import Distance
from skadi.lists.match import Wanted, near
from skadi.lists.names import fold
from skadi.lists.sites import Listing


def length_of(listing: Listing, distances: list[Distance]) -> float | None:
    """Read the length in a title, or the name of a distance, such as "Trail Longo"."""
    title = f" {fold(listing.title)} "
    named = [item for item in distances if f" {fold(item.name)} " in title]
    longest = max(named, key=lambda item: len(item.name), default=None)
    return listing.kilometres() or (longest.distance_km if longest else None)


def may_run(wanted: Wanted, length: float | None) -> bool:
    """Tell whether an athlete can be in a list of this length."""
    return length is None or wanted.kilometres is None or near(length, wanted.kilometres)
