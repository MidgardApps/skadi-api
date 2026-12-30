"""The list of the races in a season."""

from collections import Counter
from collections.abc import Sequence
from datetime import date
from uuid import UUID

from sqlalchemy.orm import Session

from skadi.auth.models import User
from skadi.catalog.models import Race
from skadi.catalog.views import card
from skadi.deps import Context
from skadi.season.models import Enrollment, TeamRace
from skadi.season.queries import entries, people
from skadi.season.views import EnrollmentView, SeasonCard, enrollment_view, terms
from skadi.social.again import unanswered
from skadi.teams.access import Access
from skadi.vault.sharing import sharing_of


def cards_of(app: Context, db: Session, access: Access, year: int) -> list[SeasonCard]:
    """Describe the races of a year to one member."""
    rows = entries(db, access.team.id, date(year, 1, 1), date(year, 12, 31))
    everybody = people(db, [entry.id for entry, _ in rows])
    going = Counter(row.team_race_id for row, _ in everybody if row.status != "cancelled")
    mine = _mine(app, db, access.user, rows, everybody)
    chosen = [race for entry, race in rows if entry.stage == "selected"]
    due = unanswered(db, access.team.id, chosen, app.now().date())
    return [
        SeasonCard(
            race=card(race),
            terms=terms(entry, race.facts, access.manages(entry.section_id)),
            going=going[entry.id],
            mine=mine.get(entry.id),
            review_due=access.user.id in due.get(race.id, ()),
        )
        for entry, race in rows
    ]


def _mine(
    app: Context,
    db: Session,
    user: User,
    rows: Sequence[tuple[TeamRace, Race]],
    everybody: Sequence[tuple[Enrollment, User]],
) -> dict[UUID, EnrollmentView]:
    """Show the enrollments of the caller, by the entry of the race."""
    own = [row for row, runner in everybody if runner.id == user.id]
    facts = {entry.id: race.facts for entry, race in rows}
    sharing = sharing_of(db, [row.id for row in own])
    return {
        row.team_race_id: enrollment_view(row, user, facts[row.team_race_id], app.now(), sharing)
        for row in own
    }
