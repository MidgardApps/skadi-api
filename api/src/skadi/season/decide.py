"""Write what an admin of the team or of a section decides about a race."""

from sqlalchemy.orm import Session

from skadi.catalog.models import Race
from skadi.deps import Context
from skadi.notices.notify import notify
from skadi.season.changes import check_place
from skadi.season.ledger import share_cost
from skadi.season.models import TeamRace
from skadi.season.queries import entries_of, people
from skadi.season.terms import TermsBody, apply_terms, check_terms
from skadi.teams.access import Access
from skadi.teams.queries import audience, get_section
from skadi.vault.drops import close
from skadi.vault.ending import follow


def _check_section(
    db: Session, access: Access, race: Race, entry: TeamRace | None, body: TermsBody
) -> None:
    """Let an admin of a section give a race only to it, and refuse a section that is not there."""
    if entry is not None and "section_id" not in body.model_fields_set:
        return
    access.require(body.section_id)
    if body.section_id is not None:
        get_section(db, access.team.id, body.section_id)
    check_place(entries_of(db, access.team.id, race.id), entry, body.section_id)


def settle(
    app: Context, db: Session, access: Access, race: Race, entry: TeamRace | None, body: TermsBody
) -> TeamRace:
    """Store the terms, bring the costs in line, and tell the people of the race."""
    team_id = access.team.id
    check_terms(body, race)
    _check_section(db, access, race, entry, body)
    if entry is None:
        entry = TeamRace(team_id=team_id, race_id=race.id, created_at=app.now())
        db.add(entry)
    apply_terms(body, entry)
    db.flush()
    rows = people(db, [entry.id])
    for row, _ in rows:
        share_cost(row, entry)
    if body.stage == "dropped":
        for row, _ in sorted(rows, key=lambda pair: pair[1].id):
            close(app, db, row.id, "revoked", access.user.id)
    follow(app, db, entry)
    if body.stage == "selected":
        others = {row.user_id for row in audience(db, team_id, entry.section_id)}
        others.discard(access.user.id)
        notify(db, app.now(), sorted(others), "race_selected", team_id, race.id)
    db.commit()
    return entry
