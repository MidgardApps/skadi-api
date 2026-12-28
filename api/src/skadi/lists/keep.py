"""Store what was found, and tell people."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from skadi.catalog.distances import Distance
from skadi.catalog.facts import Facts
from skadi.deps import Context
from skadi.lists.match import near
from skadi.lists.reader import Found
from skadi.notices.notify import notify
from skadi.results.entry import Entry
from skadi.results.models import Result, ResultRefusal
from skadi.results.store import store_entry
from skadi.season.queries import section_of
from skadi.teams.models import SectionMember
from skadi.teams.queries import lock_team, members_with


def _distance(facts: Facts, item: Found) -> tuple[Distance | None, bool]:
    """Say which distance a line is about, and whether that is certain."""
    active = facts.active_distances()
    chosen = item.match.wanted.distance_id
    if chosen is not None:
        return facts.distance(chosen), True
    if item.kilometres is not None:
        close = [entry for entry in active if near(entry.distance_km, item.kilometres)]
        return (close[0], False) if close else (None, False)
    return (active[0], True) if len(active) == 1 else (None, False)


def keep(
    app: Context, db: Session, race_id: UUID, team_id: UUID, facts: Facts, found: list[Found]
) -> None:
    """Store the results of one team. What somebody typed or deleted meanwhile stays."""
    lock_team(db, team_id)
    members = {row.user_id for row in members_with(db, team_id)}
    typed = select(Result.user_id).where(Result.team_id == team_id, Result.race_id == race_id)
    refused = select(ResultRefusal.user_id).where(
        ResultRefusal.team_id == team_id, ResultRefusal.race_id == race_id
    )
    waiting = members - set(db.scalars(typed)) - set(db.scalars(refused))
    for item in found:
        user_id, line = item.match.wanted.user_id, item.match.line
        distance, sure = _distance(facts, item)
        if item.match.wanted.team_id != team_id or distance is None or user_id not in waiting:
            continue
        entry = Entry(
            distance_name=distance.name[:120],
            distance_km=distance.distance_km,
            elevation_gain_m=distance.elevation_gain_m,
            outcome=line.outcome,
            seconds=line.seconds,
            overall_rank=line.rank,
            gender_rank=line.gender_rank,
            category_rank=line.category_rank,
            category=line.category,
            finishers=item.finishers,
        )
        row = store_entry(db, app.now(), race_id, team_id, user_id, entry)
        row.confirmed = sure and item.match.certain
        kind = "result_added" if row.confirmed else "result_match"
        notify(db, app.now(), [user_id], kind, team_id, race_id)
    db.commit()


def tell_leads(app: Context, db: Session, race_id: UUID, teams: list[UUID]) -> None:
    """Ask who decides about the race to import the list by hand, once."""
    for team_id in teams:
        admins = {row.user_id for row in members_with(db, team_id, "admin")}
        section = section_of(db, team_id, race_id)
        if section is not None:
            leads = select(SectionMember.user_id).where(
                SectionMember.section_id == section, SectionMember.role == "admin"
            )
            admins |= set(db.scalars(leads))
        notify(db, app.now(), sorted(admins), "results_unread", team_id, race_id)
