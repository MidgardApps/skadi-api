"""What a device says about a run, and whether a person can do that."""

from datetime import date
from typing import Annotated, Literal

from pydantic import Field

from skadi.errors import ApiError
from skadi.fields import Body, Latitude, Longitude

type Surface = Literal["road", "trail", "other"]
_Metres = Annotated[int, Field(ge=500, le=400_000)]
_Seconds = Annotated[int, Field(ge=60, le=864_000)]
_Best = Annotated[int | None, Field(ge=60, le=864_000)]

# Seconds for each kilometre. The world records are slower.
_FASTEST = 125
# A run that climbs more than this share of its length is not one.
_STEEPEST = 0.6
# Files round the time and the length.
_SLACK = 0.98


class Measures(Body):
    """The numbers of one run."""

    day: date
    distance_m: _Metres
    climb_m: Annotated[int, Field(ge=0, le=30_000)]
    # The time that the device shows, with the stops that it did not pause.
    seconds: _Seconds
    # Without any stop. An app older than 1.11.0 sends none.
    moving_seconds: Annotated[int | None, Field(ge=60, le=864_000)] = None
    descent_m: Annotated[int | None, Field(ge=0, le=30_000)] = None
    best_1k: _Best = None
    best_5k: _Best = None
    best_10k: _Best = None
    best_half: _Best = None
    best_marathon: _Best = None

    def bests(self) -> list[tuple[float, int]]:
        """Return the length in kilometres and the time of each best effort, shortest first."""
        pairs = (
            (1.0, self.best_1k),
            (5.0, self.best_5k),
            (10.0, self.best_10k),
            (21.0975, self.best_half),
            (42.195, self.best_marathon),
        )
        return [(km, seconds) for km, seconds in pairs if seconds is not None]

    @property
    def moving(self) -> int:
        """Return the moving time, or else the whole time."""
        return self.moving_seconds or self.seconds


class TrainingBody(Measures):
    """A training. It has no map, and no place."""

    surface: Surface


Point = tuple[Latitude, Longitude]


class RaceRunBody(Measures):
    """A run in a race that the member signed up for, with its simplified course."""

    track: Annotated[list[Point], Field(min_length=2, max_length=300)]


def _paces(body: Measures) -> list[float]:
    """Return the seconds for each kilometre of every best effort, shortest first."""
    return [seconds / km for km, seconds in body.bests()]


def check_measures(body: Measures, today: date) -> None:
    """Refuse a run that nobody can have done, or that does not agree with itself."""
    paces = _paces(body)
    km = body.distance_m / 1000
    possible = (
        date(2000, 1, 1) <= body.day <= today,
        body.moving <= body.seconds,
        min([body.moving / km, *paces]) >= _FASTEST,
        max(body.climb_m, body.descent_m or 0) <= _STEEPEST * body.distance_m,
        # The fastest kilometre is at least as fast as the fastest five, and so on.
        all(later >= earlier * _SLACK for earlier, later in zip(paces, paces[1:], strict=False)),
        all(length * _SLACK <= km for length, _ in body.bests()),
    )
    if not all(possible):
        raise ApiError(422, "implausible", "Estes valores não podem ser de uma corrida.")
