"""Routes of the address that a member shows to the admins of one team, and hides again."""

from fastapi import APIRouter
from pydantic import BaseModel

from skadi.deps import App, Db
from skadi.errors import not_found
from skadi.fields import Body, TextVersion
from skadi.teams import consent
from skadi.teams.access import Access, Member
from skadi.teams.models import Membership
from skadi.teams.queries import lock_team

router = APIRouter(prefix="/api/v1/teams/{team_id}/profiles/me/address", tags=["profiles"])


class AddressView(BaseModel):
    """Whether the admins see the address of the caller, and the text to accept before."""

    shown: bool
    consent: consent.Consent


class AddressBody(Body):
    """The text that the member accepted."""

    consent_version: TextVersion


def _own(db: Db, access: Access) -> Membership:
    """Lock the team and return the membership of the caller."""
    lock_team(db, access.team.id)
    row = db.get(Membership, (access.team.id, access.user.id), populate_existing=True)
    if row is None:
        raise not_found()
    return row


@router.get("")
def address(access: Member, db: Db) -> AddressView:
    """Tell whether the admins see the own address. It starts hidden."""
    row = db.get_one(Membership, (access.team.id, access.user.id))
    return AddressView(shown=row.address_consent is not None, consent=consent.current_address())


@router.put("", status_code=204)
def show_address(body: AddressBody, access: Member, app: App, db: Db) -> None:
    """Show the own address to the admins of the team."""
    consent.require(body.consent_version, consent.ADDRESS_CURRENT)
    row = _own(db, access)
    row.address_consent, row.address_shown_at = body.consent_version, app.now()
    db.commit()


@router.delete("", status_code=204)
def hide_address(access: Member, db: Db) -> None:
    """Hide the own address again, at once."""
    row = _own(db, access)
    row.address_consent = row.address_shown_at = None
    db.commit()
