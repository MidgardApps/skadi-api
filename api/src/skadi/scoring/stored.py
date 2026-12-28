"""Keep the scores of a team in the database, and read them a page at a time (APP-SQL-003)."""

from datetime import date
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    Select,
    Text,
    and_,
    cast,
    delete,
    func,
    literal_column,
    or_,
    select,
    tuple_,
)
from sqlalchemy.orm import Session

from skadi import __version__
from skadi.catalog.models import Race
from skadi.catalog.queries import races_between, visible
from skadi.deps import Context
from skadi.history.models import PastRace
from skadi.models import Base
from skadi.paging import Position
from skadi.scoring.models import RaceScore, RankingState, TeamScoring
from skadi.scoring.ranked import Ranked, Scored, rank, scoring_of
from skadi.scoring.totals import Score
from skadi.season.models import Enrollment, TeamRace
from skadi.social.models import Rating, Vote
from skadi.teams.models import Team
from skadi.teams.queries import lock_team


def _versions(table: type[Base]) -> Select[str]:
    """Count the rows of a table and add up their versions.

    Postgres gives every written row the number of its transaction (`xmin`), and the numbers grow.
    So a change of any row changes the sum or the count, and no code has to report it.
    """
    version = cast(cast(literal_column(f"{table.__tablename__}.xmin"), Text), BigInteger)
    return select(func.concat(func.count(), ":", func.sum(version))).select_from(table)


def _seen(app: Context, db: Session, team_id: UUID) -> str:
    """Describe everything that the scores of a team come from, also the day and the release."""
    own = (TeamScoring, Vote, Rating, PastRace, TeamRace)
    parts = [
        *(_versions(table).where(table.team_id == team_id) for table in own),
        _versions(Enrollment)
        .join(TeamRace, TeamRace.id == Enrollment.team_race_id)
        .where(TeamRace.team_id == team_id),
        _versions(Team).where(Team.id == team_id),
        _versions(Race).where(visible(team_id)),
    ]
    row = db.execute(select(*(part.scalar_subquery() for part in parts))).one()
    return " ".join((__version__, app.now().date().isoformat(), *map(str, row)))


def refresh(app: Context, db: Session, team: Team) -> None:
    """Score every race of a team again when anything changed since the last time."""
    state = db.get(RankingState, team.id)
    if state is not None and state.seen == _seen(app, db, team.id):
        return
    # One request does the work, and the others wait for it here.
    lock_team(db, team.id)
    db.refresh(team)
    # Before the rows are read, so that a change in between makes the scores old again.
    seen = _seen(app, db, team.id)
    state = db.get(RankingState, team.id, populate_existing=True)
    if state is None or state.seen != seen:
        _store(app, db, team)
        db.merge(RankingState(team_id=team.id, seen=seen))
    db.commit()


def _store(app: Context, db: Session, team: Team) -> None:
    """Write the scores. A row that stays the same is not written."""
    races = races_between(db, team.id, date.min, None)
    before = {
        row.race_id: row
        for row in db.scalars(select(RaceScore).where(RaceScore.team_id == team.id))
    }
    for item in rank(app, db, team, scoring_of(db, team.id), races):
        found = item.ranked
        row = before.pop(found.race_id, None) or RaceScore(team_id=team.id, race_id=found.race_id)
        row.start_date, row.total = item.position.day, item.position.total
        row.home_km, row.stage = found.home_km, found.stage
        row.score = found.score.model_dump_json()
        db.add(row)
    gone = RaceScore.race_id.in_(list(before))
    db.execute(delete(RaceScore).where(RaceScore.team_id == team.id, gone))


def score_page(
    db: Session, team_id: UUID, period: tuple[date, date | None], limit: int, after: Position | None
) -> list[Scored]:
    """List some races of a period, best first, from the one after a position."""
    first, last = period
    query = select(RaceScore).where(RaceScore.team_id == team_id, RaceScore.start_date >= first)
    if last is not None:
        query = query.where(RaceScore.start_date <= last)
    if after is not None:
        later = tuple_(RaceScore.start_date, RaceScore.race_id) > (after.day, after.race_id)
        query = query.where(
            or_(RaceScore.total < after.total, and_(RaceScore.total == after.total, later))
        )
    query = query.order_by(RaceScore.total.desc(), RaceScore.start_date, RaceScore.race_id)
    return [_scored(row) for row in db.scalars(query.limit(limit))]


def _scored(row: RaceScore) -> Scored:
    """Read a stored score."""
    ranked = Ranked(
        race_id=row.race_id,
        home_km=row.home_km,
        stage=row.stage,
        score=Score.model_validate_json(row.score),
    )
    return Scored(Position(row.total, row.start_date, row.race_id), ranked)
