"""Keep the scores in the database, and read them a page at a time (APP-SQL-003)."""

from datetime import date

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
from skadi.scoring.models import StoredScore
from skadi.scoring.ranked import Ranked, Scored, rank
from skadi.scoring.saved import Panel, scoring_of
from skadi.scoring.totals import Score
from skadi.season.models import Enrollment, TeamRace
from skadi.social.models import Rating, Vote
from skadi.teams.models import Section, SectionMember, Team
from skadi.teams.queries import lock_team


def _versions(table: type[Base]) -> Select[str]:
    """Count the rows of a table and add up their versions.

    Postgres gives every written row the number of its transaction (`xmin`), and the numbers grow.
    So a change of any row changes the sum or the count, and no code has to report it.
    """
    version = cast(cast(literal_column(f"{table.__tablename__}.xmin"), Text), BigInteger)
    return select(func.concat(func.count(), ":", func.sum(version))).select_from(table)


def _seen(app: Context, db: Session, panel: Panel) -> str:
    """Describe everything that the scores come from, also the day and the release."""
    team_id, own = panel.team.id, (Vote, Rating, PastRace, TeamRace)
    parts = [
        *(_versions(table).where(table.team_id == team_id) for table in own),
        _versions(Enrollment)
        .join(TeamRace, TeamRace.id == Enrollment.team_race_id)
        .where(TeamRace.team_id == team_id),
        _versions(Team).where(Team.id == team_id),
        _versions(Race).where(visible(team_id)),
        _versions(panel.settings).where(panel.settings.owner_id == panel.id),
    ]
    if panel.section is not None:
        members = _versions(SectionMember).where(SectionMember.section_id == panel.id)
        parts += [members, _versions(Section).where(Section.id == panel.id)]
    row = db.execute(select(*(part.scalar_subquery() for part in parts))).one()
    return " ".join((__version__, app.now().date().isoformat(), *map(str, row)))


def refresh(app: Context, db: Session, panel: Panel) -> None:
    """Score every race again when anything changed since the last time."""
    state = db.get(panel.state, panel.id)
    if state is not None and state.seen == _seen(app, db, panel):
        return
    # One request does the work, and the others wait for it here.
    lock_team(db, panel.team.id)
    db.refresh(panel.team)
    # Before the rows are read, so that a change in between makes the scores old again.
    seen = _seen(app, db, panel)
    state = db.get(panel.state, panel.id, populate_existing=True)
    if state is None or state.seen != seen:
        _store(app, db, panel)
        db.merge(panel.state(owner_id=panel.id, seen=seen))
    db.commit()


def _store(app: Context, db: Session, panel: Panel) -> None:
    """Write the scores. A row that stays the same is not written."""
    table = panel.scores
    races = races_between(db, panel.team.id, date.min, None)
    rows = db.scalars(select(table).where(table.owner_id == panel.id))
    before = {row.race_id: row for row in rows}
    for item in rank(app, db, panel, scoring_of(db, panel), races):
        found = item.ranked
        row = before.pop(found.race_id, None) or table(owner_id=panel.id, race_id=found.race_id)
        row.start_date, row.total = item.position.day, item.position.total
        row.home_km, row.stage = found.home_km, found.stage
        row.score = found.score.model_dump_json()
        db.add(row)
    db.execute(delete(table).where(table.owner_id == panel.id, table.race_id.in_(list(before))))


def score_page(
    db: Session, panel: Panel, period: tuple[date, date | None], limit: int, after: Position | None
) -> list[Scored]:
    """List some races of a period, best first, from the one after a position."""
    table, (first, last) = panel.scores, period
    query = select(table).where(table.owner_id == panel.id, table.start_date >= first)
    if last is not None:
        query = query.where(table.start_date <= last)
    if after is not None:
        later = tuple_(table.start_date, table.race_id) > (after.day, after.race_id)
        query = query.where(or_(table.total < after.total, and_(table.total == after.total, later)))
    query = query.order_by(table.total.desc(), table.start_date, table.race_id)
    return [_scored(row) for row in db.scalars(query.limit(limit))]


def _scored(row: StoredScore) -> Scored:
    """Read a stored score."""
    ranked = Ranked(
        race_id=row.race_id,
        home_km=row.home_km,
        stage=row.stage,
        score=Score.model_validate_json(row.score),
    )
    return Scored(Position(row.total, row.start_date, row.race_id), ranked)
