"""What the API shows of a season."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel

from skadi.auth.models import User
from skadi.catalog.facts import Facts
from skadi.catalog.views import RaceCard
from skadi.season.ledger import athlete_share
from skadi.season.models import Enrollment, TeamRace
from skadi.season.pricing import Quote, quote
from skadi.vault.sharing import Sharing

type Stage = Literal["candidate", "selected", "dropped"]
type Subsidy = Literal["none", "percent", "cap"]
type Status = Literal["interested", "approved", "enrolled", "confirmed", "cancelled"]
type Payment = Literal["pending", "paid_by_team", "reimbursed", "paid_by_athlete"]


class Terms(BaseModel):
    """What the team decided about a race."""

    stage: str
    deadline: datetime | None
    distance_ids: list[UUID]
    subsidy_kind: str
    subsidy_value: int
    # Always 0. Version 1 of the API keeps both for old clients.
    priority: int
    quality: int
    notes: str
    # Empty for a race of the whole team.
    section_id: UUID | None


class EnrollmentView(BaseModel):
    """An enrollment with its costs. Only admins and the athlete see it."""

    id: UUID
    user_id: UUID
    alias: str
    distance_id: UUID | None
    distance_name: str
    federated: bool
    status: str
    bib: str | None
    tier_name: str
    quoted_price_cents: int | None
    actual_price_cents: int | None
    team_share_cents: int
    athlete_share_cents: int
    payment: str
    # The price today, to compare with the kept one.
    today: Quote | None
    # `ready`, `awaiting_approval`, or `missing`, with the shared or requested fields.
    data: str
    data_fields: list[str]
    data_until: datetime | None


class Runner(BaseModel):
    """Somebody of the team who goes to a race."""

    user_id: UUID
    alias: str
    distance_id: UUID | None
    distance_name: str
    status: str


class SeasonCard(BaseModel):
    """A race of the season in a list. A race of two sections has a card for each."""

    entry_id: UUID
    race: RaceCard
    terms: Terms
    going: int
    mine: EnrollmentView | None
    # The race is over, the caller took part, and has not said yet whether to come back.
    review_due: bool


class EntryRef(BaseModel):
    """An entry of a race: for the whole team, or for one section."""

    id: UUID
    # Empty for the whole team.
    section_id: UUID | None
    stage: str


class SeasonRace(BaseModel):
    """A race of the season with everybody who goes."""

    race_id: UUID
    entry_id: UUID
    # Every entry of the race, also this one.
    entries: list[EntryRef]
    # The section whose key opens the data for this race. Empty means the key of the team.
    key_section_id: UUID | None
    terms: Terms
    runners: list[Runner]
    mine: EnrollmentView | None


def offered(entry: TeamRace, facts: Facts) -> list[UUID]:
    """Return the distances of the team that the race still has. None means every distance.

    The row keeps the others, because a distance that the calendar withdrew can come back.
    """
    active = {item.id for item in facts.active_distances()}
    return [ident for ident in entry.distance_ids if ident in active]


def terms(entry: TeamRace, facts: Facts) -> Terms:
    """Show the decision of a team."""
    return Terms(
        stage=entry.stage,
        deadline=entry.deadline,
        distance_ids=offered(entry, facts),
        subsidy_kind=entry.subsidy_kind,
        subsidy_value=entry.subsidy_value,
        priority=0,
        quality=0,
        notes=entry.notes,
        section_id=entry.section_id,
    )


def enrollment_view(
    row: Enrollment, user: User, facts: Facts, now: datetime, sharing: dict[UUID, Sharing]
) -> EnrollmentView:
    """Show an enrollment."""
    shared = sharing.get(row.id, Sharing())
    return EnrollmentView(
        id=row.id,
        user_id=user.id,
        alias=user.alias,
        distance_id=row.distance_id,
        distance_name=row.distance_name,
        federated=row.federated,
        status=row.status,
        bib=row.bib,
        tier_name=row.tier_name,
        quoted_price_cents=row.quoted_price_cents,
        actual_price_cents=row.actual_price_cents,
        team_share_cents=row.team_share_cents,
        athlete_share_cents=athlete_share(row),
        payment=row.payment,
        today=quote(facts, row.distance_id, now, row.federated),
        data=shared.state,
        data_fields=shared.fields,
        data_until=shared.expires_at,
    )


def runner(row: Enrollment, user: User) -> Runner:
    """Show a person in the list of who goes."""
    return Runner(
        user_id=user.id,
        alias=user.alias,
        distance_id=row.distance_id,
        distance_name=row.distance_name,
        status=row.status,
    )
