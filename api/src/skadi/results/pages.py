"""Read the own result of an athlete from the one page that they gave."""

from datetime import datetime, timedelta
from uuid import UUID

from pydantic import ValidationError
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from skadi.deps import Context
from skadi.lists.columns import Columns
from skadi.lists.job import source_of
from skadi.lists.lines import Line
from skadi.lists.match import Wanted, match_lines
from skadi.lists.pages import PageRefused
from skadi.lists.sites import Listing
from skadi.lists.visits import Reading
from skadi.logging import log
from skadi.notices.notify import notify
from skadi.results.entry import Entry, with_line
from skadi.results.models import Result, ResultName, ResultPage, ResultRefusal
from skadi.results.store import store_entry
from skadi.season.models import Enrollment, TeamRace

_KEEP = timedelta(days=14)
# The worker gave up, or it is not running.
_LOST = timedelta(hours=1)


def state_of(row: ResultPage, now: datetime) -> str:
    """Return the state of a page. Nobody waits longer than an hour."""
    if row.state == "waiting" and row.asked_at < now - _LOST:
        return "unreachable"
    return row.state


def names_of(db: Session, user_id: UUID) -> tuple[str, ...]:
    """Return the names that an athlete has in lists."""
    found = select(ResultName.name).where(ResultName.user_id == user_id).order_by(ResultName.name)
    return tuple(db.scalars(found))


def result_of(db: Session, team_id: UUID, race_id: UUID, user_id: UUID) -> Result | None:
    """Return the result of an athlete in a race."""
    row: Result | None = db.scalar(
        select(Result).where(
            Result.team_id == team_id, Result.race_id == race_id, Result.user_id == user_id
        )
    )
    return row


def _wanted(db: Session, page: ResultPage) -> Wanted:
    """Say who to look for: the name of the request, or the names of the profile, and the bib."""
    bib = db.scalar(
        select(Enrollment.bib)
        .join(TeamRace, TeamRace.id == Enrollment.team_race_id)
        .where(TeamRace.team_id == page.team_id, TeamRace.race_id == page.race_id)
        .where(Enrollment.user_id == page.user_id)
    )
    names = (page.name,) if page.name else names_of(db, page.user_id)
    return Wanted(page.team_id, page.user_id, names, bib or "")


def _finish(app: Context, db: Session, page: ResultPage, state: str, line: Line | None) -> None:
    """Store how the reading ended, and keep the row if the athlete has no result yet."""
    entry = _entry(page, line) if line else None
    page.state, page.name = "unreadable" if line and not entry else state, None
    log("result page read", kind=page.state)
    if entry is not None and result_of(db, page.team_id, page.race_id, page.user_id) is None:
        _keep(app, db, page, entry)


def fetch(app: Context, db: Session, payload: dict[str, str]) -> None:
    """Read one page, keep the row of its athlete, and ask whether it is right."""
    key = (UUID(payload["team"]), UUID(payload["user"]), UUID(payload["race"]))
    page = db.get(ResultPage, key)
    if page is None or page.state != "waiting":
        return
    wanted, address = _wanted(db, page), page.address
    # The site can take a minute. No transaction stays open meanwhile.
    db.commit()
    state, line = _look(app, address, wanted)
    page = db.get(ResultPage, key, with_for_update=True, populate_existing=True)
    # The athlete can ask for another page, or leave the team, while this one is read.
    if page is None or page.address != address:
        return
    _finish(app, db, page, state, line)
    db.commit()


def _look(app: Context, address: str, wanted: Wanted) -> tuple[str, Line | None]:
    """Open the page and find the athlete in it. Nothing else of the list is kept."""
    if not wanted.names:
        return "not_found", None
    source = source_of(app)
    try:
        body = source.read_given(address)
    except PageRefused as refused:
        return ("refused" if refused.final else "unreachable"), None
    lines = Columns(source, Reading()).lines(Listing(address), body)
    if not lines:
        return "unreadable", None
    found = match_lines(lines, [wanted])
    return ("found", found[0].line) if found else ("not_found", None)


def _entry(page: ResultPage, line: Line) -> Entry | None:
    """Build the result, or nothing for a row that no result can have, such as a time of 50 s."""
    ran = Entry(
        distance_name=page.distance_name,
        distance_km=page.distance_km,
        elevation_gain_m=page.elevation_gain_m,
    )
    try:
        return with_line(ran, line)
    except ValidationError:
        return None


def _keep(app: Context, db: Session, page: ResultPage, entry: Entry) -> None:
    """Store the row as a match that the athlete has to confirm."""
    db.execute(
        delete(ResultRefusal).where(
            ResultRefusal.team_id == page.team_id,
            ResultRefusal.user_id == page.user_id,
            ResultRefusal.race_id == page.race_id,
        )
    )
    row = store_entry(db, app.now(), page.race_id, page.team_id, page.user_id, entry)
    row.link, row.confirmed = page.address, False
    about = page.asked_at.isoformat()
    notify(db, app.now(), [page.user_id], "result_match", page.team_id, page.race_id, about)


def prune(db: Session, now: datetime) -> None:
    """Forget the pages of two weeks ago. A result that was found keeps its link."""
    db.execute(delete(ResultPage).where(ResultPage.asked_at < now - _KEEP))
