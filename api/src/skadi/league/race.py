"""Whether a run belongs to a race: the right person, day, length, and place."""

from datetime import timedelta
from math import asin, cos, radians, sin, sqrt
from uuid import UUID

from sqlalchemy.orm import Session

from skadi.catalog.facts import Facts
from skadi.catalog.models import Race
from skadi.errors import ApiError
from skadi.league.measures import RaceRunBody, Surface
from skadi.season.queries import check_in_season, enrollment_of

# Watches and courses differ, more so under trees and between mountains.
_SHARE, _METRES = 0.2, 1000
# The calendar often knows only the town.
_NEAR_KM = 60.0


def _km(first: tuple[float, float], second: tuple[float, float]) -> float:
    """Return the distance between two places."""
    lat1, lon1, lat2, lon2 = (radians(angle) for angle in (*first, *second))
    half = sin((lat2 - lat1) / 2) ** 2 + cos(lat1) * cos(lat2) * sin((lon2 - lon1) / 2) ** 2
    return 2 * 6371 * asin(sqrt(min(1.0, half)))


def _fits(body: RaceRunBody, facts: Facts, course_m: int | None) -> bool:
    """Tell whether the file is of this race."""
    # A race can start at midnight, or end on the next day.
    if not facts.start_date <= body.day <= facts.start_date + timedelta(days=1):
        return False
    if course_m and abs(body.distance_m - course_m) > _SHARE * course_m + _METRES:
        return False
    if facts.latitude is None or facts.longitude is None:
        return True
    return _km(body.track[0], (facts.latitude, facts.longitude)) <= _NEAR_KM


def surface_of(event_type: str) -> Surface:
    """Return the surface of a race."""
    if event_type in {"road", "track"}:
        return "road"
    return "trail" if event_type == "trail" else "other"


def check_race(
    db: Session, team_id: UUID, race_id: UUID, user_id: UUID, body: RaceRunBody
) -> tuple[Surface, int | None]:
    """Return the surface and the official length of a race that somebody ran."""
    check_in_season(db, team_id, race_id)
    own = enrollment_of(db, team_id, race_id, user_id)
    if own is None or own.status not in {"enrolled", "confirmed"}:
        raise ApiError(409, "not_enrolled", "Só podes juntar o mapa de uma prova com inscrição.")
    facts = db.get_one(Race, race_id).facts
    found = facts.distance(own.distance_id) if own.distance_id else None
    course_m = round(found.distance_km * 1000) if found else None
    if not _fits(body, facts, course_m):
        raise ApiError(422, "another_race", "O ficheiro não parece ser desta prova.")
    return surface_of(facts.event_type), course_m
