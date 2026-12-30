"""The boards of the league. Postgres adds up and ranks the runs."""

from datetime import date
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, TypeAdapter
from sqlalchemy import text
from sqlalchemy.orm import Session

type Kind = Literal["training", "race"]

_TOP = 10

# A race counts with its official length and time when the team has them. `effort_m` is the length
# of a trail with its climb: 100 metres up count as one kilometre. A training counts with its moving
# time.
_BOARDS = text(
    """
WITH shown AS (
    SELECT runs.user_id, runs.day, runs.surface, runs.climb_m, runs.best_1k, runs.best_5k,
        runs.best_10k, runs.best_half, runs.best_marathon,
        coalesce(runs.course_m, runs.distance_m)::float8 AS metres,
        CASE WHEN runs.race_id IS NULL THEN coalesce(runs.moving_seconds, runs.seconds)
            ELSE coalesce(results.seconds, runs.seconds) END::float8 AS seconds
    FROM runs
    LEFT JOIN results ON results.team_id = runs.team_id AND results.race_id = runs.race_id
        AND results.user_id = runs.user_id AND results.confirmed AND results.seconds IS NOT NULL
    WHERE runs.team_id = :team_id
        AND runs.hidden_reason IS NULL
        AND (runs.race_id IS NOT NULL) = :races
        AND runs.day BETWEEN :first AND :last
        AND (CAST(:section_id AS uuid) IS NULL OR runs.user_id IN (
            SELECT section_members.user_id FROM section_members
            WHERE section_members.section_id = CAST(:section_id AS uuid)
        ))
),
measured AS (
    SELECT *,
        metres + 10 * climb_m AS effort_m,
        surface = 'road' AND abs(metres - 5000) <= 55 AS is_5k,
        surface = 'road' AND abs(metres - 10000) <= 110 AS is_10k,
        surface = 'road' AND abs(metres - 21097.5) <= 232 AS is_half,
        surface = 'road' AND abs(metres - 42195) <= 464 AS is_marathon
    FROM shown
),
weeks AS (
    SELECT DISTINCT user_id, (day - DATE '2001-01-01') / 7 AS week FROM measured
),
streaks AS (
    SELECT user_id, count(*) AS weeks
    FROM (
        SELECT user_id, week - row_number() OVER (PARTITION BY user_id ORDER BY week) AS streak
        FROM weeks
    ) AS numbered
    GROUP BY user_id, streak
),
people AS (
    SELECT user_id,
        sum(metres) AS distance,
        sum(climb_m)::float8 AS climb,
        count(*)::float8 AS runs,
        max(metres) AS longest,
        max(1000 * climb_m / metres) FILTER (WHERE metres >= 5000 AND climb_m > 0) AS steepest,
        min(best_1k)::float8 AS fastest_1k,
        CASE WHEN :races THEN min(seconds) FILTER (WHERE is_5k) ELSE min(best_5k) END
            AS fastest_5k,
        CASE WHEN :races THEN min(seconds) FILTER (WHERE is_10k) ELSE min(best_10k) END
            AS fastest_10k,
        CASE WHEN :races THEN min(seconds) FILTER (WHERE is_half) ELSE min(best_half) END
            AS fastest_half,
        CASE WHEN :races THEN min(seconds) FILTER (WHERE is_marathon) ELSE min(best_marathon) END
            AS fastest_marathon,
        min(1000 * seconds / metres) FILTER (
            WHERE :races AND surface = 'road' AND NOT (is_5k OR is_10k OR is_half OR is_marathon)
        ) AS road_other,
        min(1000 * seconds / effort_m) FILTER (
            WHERE surface = 'trail' AND metres >= 5000 AND metres < 21500
        ) AS trail_short,
        min(1000 * seconds / effort_m) FILTER (
            WHERE surface = 'trail' AND metres >= 21500 AND metres < 42500
        ) AS trail_medium,
        min(1000 * seconds / effort_m) FILTER (
            WHERE surface = 'trail' AND metres >= 42500 AND metres < 80500
        ) AS trail_long,
        min(1000 * seconds / effort_m) FILTER (
            WHERE surface = 'trail' AND metres >= 80500
        ) AS trail_ultra
    FROM measured
    GROUP BY user_id
),
scores AS (
    SELECT people.user_id, board.place, board.key, board.value,
        rank() OVER (
            PARTITION BY board.key
            ORDER BY CASE WHEN board.high THEN -board.value ELSE board.value END
        ) AS rank
    FROM people
    JOIN (SELECT user_id, max(weeks)::float8 AS weeks FROM streaks GROUP BY user_id) AS streak
        ON streak.user_id = people.user_id
    CROSS JOIN LATERAL (VALUES
        (1, 'distance', true, distance),
        (2, 'climb', true, nullif(climb, 0)),
        (3, 'fastest_1k', false, fastest_1k),
        (4, 'fastest_5k', false, fastest_5k),
        (5, 'fastest_10k', false, fastest_10k),
        (6, 'fastest_half', false, fastest_half),
        (7, 'fastest_marathon', false, fastest_marathon),
        (8, 'road_other', false, road_other),
        (9, 'trail_short', false, trail_short),
        (10, 'trail_medium', false, trail_medium),
        (11, 'trail_long', false, trail_long),
        (12, 'trail_ultra', false, trail_ultra),
        (13, 'longest', true, longest),
        (14, 'runs', true, runs),
        (15, 'weeks', true, streak.weeks),
        (16, 'steepest', true, steepest)
    ) AS board (place, key, high, value)
    WHERE board.value IS NOT NULL
)
SELECT scores.key, scores.rank, scores.user_id, users.alias, scores.value
FROM scores JOIN users ON users.id = scores.user_id
WHERE scores.rank <= :top OR scores.user_id = :me
ORDER BY scores.place, scores.rank, users.alias, scores.user_id
"""
)


class Place(BaseModel):
    """Somebody on a board."""

    rank: int
    user_id: UUID
    alias: str
    # Metres, a count, seconds, or seconds for each kilometre, as the key of the board says.
    value: float


class _Row(Place):
    """A place with its board."""

    key: str


_ROWS = TypeAdapter(list[_Row])


class Board(BaseModel):
    """One list. A board that nobody is on is left out."""

    # `distance`, `climb`, `fastest_1k`, and so on. The list can grow.
    key: str
    places: list[Place]


def boards(
    db: Session,
    team_id: UUID,
    me: UUID,
    kind: Kind,
    period: tuple[date, date],
    section_id: UUID | None,
) -> list[Board]:
    """Return the first ten of every board, and the place of the caller."""
    found = db.execute(
        _BOARDS,
        {
            "team_id": team_id,
            "me": me,
            "races": kind == "race",
            "first": period[0],
            "last": period[1],
            "section_id": section_id,
            "top": _TOP,
        },
    )
    rows = _ROWS.validate_python(found.mappings().all())
    lists: dict[str, list[Place]] = {}
    for row in rows:
        lists.setdefault(row.key, []).append(row)
    return [
        Board(key=key, places=[Place(**row.model_dump(exclude={"key"})) for row in places])
        for key, places in lists.items()
    ]
