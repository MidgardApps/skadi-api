"""Routes of the races in a season."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query

from skadi.catalog.models import Race
from skadi.catalog.queries import get_race
from skadi.deps import App, Db
from skadi.errors import ApiError
from skadi.season.cards import cards_of
from skadi.season.changes import changed_entry, meant_entry
from skadi.season.choice import EntryId, shown_entry
from skadi.season.decide import settle
from skadi.season.models import TeamRace
from skadi.season.queries import entries_of, people
from skadi.season.terms import NewEntry, TermsBody
from skadi.season.views import EntryRef, SeasonCard, SeasonRace, enrollment_view, runner, terms
from skadi.teams.access import Access, Lead, Member
from skadi.teams.queries import lock_team
from skadi.vault.sharing import sharing_of
from skadi.vault.target import key_section

router = APIRouter(prefix="/api/v1/teams/{team_id}/season", tags=["season"])


@router.get("")
def season(
    access: Member, app: App, db: Db, year: Annotated[int, Query(ge=2000, le=2100)]
) -> list[SeasonCard]:
    """List the races of a year."""
    return cards_of(app, db, access, year)


@router.post("", status_code=201)
def add_entry(body: NewEntry, access: Lead, app: App, db: Db) -> SeasonRace:
    """Add a race for the whole team, or for a section next to the ones that have it."""
    lock_team(db, access.team.id)
    race = get_race(db, access.team.id, body.race_id)
    entry = settle(app, db, access, race, None, body)
    return _show(app, db, access, entry, race)


@router.get("/{race_id}")
def season_race(
    race_id: UUID, access: Member, app: App, db: Db, entry_id: EntryId = None
) -> SeasonRace:
    """Return what the team decided about a race, and who goes."""
    entry, race = shown_entry(db, access, race_id, entry_id)
    return _show(app, db, access, entry, race)


def _show(app: App, db: Db, access: Access, entry: TeamRace, race: Race) -> SeasonRace:
    """Describe a race of the season to one member."""
    rows = people(db, [entry.id])
    mine = [(row, user) for row, user in rows if user.id == access.user.id]
    sharing = sharing_of(db, [row.id for row, _ in mine])
    return SeasonRace(
        race_id=race.id,
        entry_id=entry.id,
        entries=[
            EntryRef(id=row.id, section_id=row.section_id, stage=row.stage)
            for row in entries_of(db, entry.team_id, race.id)
        ],
        key_section_id=key_section(db, entry),
        terms=terms(entry, race.facts),
        runners=[runner(row, user) for row, user in rows if row.status != "cancelled"],
        mine=enrollment_view(*mine[0], race.facts, app.now(), sharing) if mine else None,
    )


@router.put("/{race_id}")
def decide(
    race_id: UUID, body: TermsBody, access: Lead, app: App, db: Db, entry_id: EntryId = None
) -> SeasonRace:
    """Add a race to the season, or change its terms.

    Without `entry_id`, a race of several sections changes in the one of `section_id`.
    """
    lock_team(db, access.team.id)
    race = get_race(db, access.team.id, race_id)
    rows = entries_of(db, access.team.id, race_id)
    entry = settle(app, db, access, race, meant_entry(rows, access, entry_id, body), body)
    return _show(app, db, access, entry, race)


@router.delete("/{race_id}", status_code=204)
def forget(race_id: UUID, access: Lead, db: Db, entry_id: EntryId = None) -> None:
    """Take a race out of the season when nobody goes."""
    lock_team(db, access.team.id)
    entry = changed_entry(entries_of(db, access.team.id, race_id), access, entry_id)
    if any(row.status != "cancelled" for row, _ in people(db, [entry.id])):
        raise ApiError(409, "has_runners", "Ainda há atletas inscritos nesta prova.")
    db.delete(entry)
    db.commit()
