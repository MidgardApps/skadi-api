"""Routes of the name and the photo that a member can show to one team, and take back."""

from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Response
from pydantic import BaseModel, Field
from sqlalchemy import select

from skadi.deps import App, Db
from skadi.errors import ApiError, not_found
from skadi.fields import Body, Line
from skadi.teams import consent
from skadi.teams.access import Member
from skadi.teams.models import TeamProfile
from skadi.teams.photo import MAX_BYTES, media_type, read_photo
from skadi.teams.queries import lock_team

router = APIRouter(prefix="/api/v1/teams/{team_id}/profiles", tags=["profiles"])


_Encoded = Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]+$", max_length=2 * MAX_BYTES)]


class ProfileBody(Body):
    """What the member shows, and the text that they accepted."""

    name: Line
    # A WebP or JPEG file as base64url without padding, as in the rest of this API. Leave it out to
    # keep the photo, and send null to remove it.
    photo: _Encoded | None = None
    consent_version: int


class ProfileView(BaseModel):
    """What a member shows to the team."""

    user_id: UUID
    name: str
    has_photo: bool
    consented_at: datetime


@router.get("")
def profiles(access: Member, db: Db) -> list[ProfileView]:
    """List the names that members chose to show. Nobody is asked to."""
    rows = db.execute(
        select(
            TeamProfile.user_id,
            TeamProfile.name,
            TeamProfile.photo.is_not(None),
            TeamProfile.consented_at,
        )
        .where(TeamProfile.team_id == access.team.id)
        .order_by(TeamProfile.name, TeamProfile.user_id)
    )
    return [
        ProfileView(user_id=user_id, name=name, has_photo=has_photo, consented_at=at)
        for user_id, name, has_photo, at in rows
    ]


@router.get("/consent")
def consent_text(access: Member) -> consent.Consent:
    """Return the text that a member accepts before anything is stored."""
    _ = access
    return consent.current()


@router.put("/me", status_code=204)
def show_me(body: ProfileBody, access: Member, app: App, db: Db) -> None:
    """Show the own name, and a photo, to the team."""
    if body.consent_version != consent.CURRENT:
        raise ApiError(409, "consent_changed", "O texto mudou. Lê-o outra vez antes de aceitares.")
    picture = None if body.photo is None else read_photo(body.photo)
    lock_team(db, access.team.id)
    row = db.get(TeamProfile, (access.team.id, access.user.id), populate_existing=True)
    row = row or TeamProfile(team_id=access.team.id, user_id=access.user.id)
    row.name, row.consent_version, row.consented_at = body.name, body.consent_version, app.now()
    if "photo" in body.model_fields_set:
        row.photo = picture
    db.add(row)
    db.commit()


@router.delete("/me", status_code=204)
def hide_me(access: Member, db: Db) -> None:
    """Take the consent back. The name and the photo are deleted now."""
    lock_team(db, access.team.id)
    row = db.get(TeamProfile, (access.team.id, access.user.id), populate_existing=True)
    if row is not None:
        db.delete(row)
    db.commit()


_PHOTO = {
    kind: {"schema": {"type": "string", "contentMediaType": kind}}
    for kind in ("image/webp", "image/jpeg")
}


@router.get(
    "/{user_id}/photo",
    response_class=Response,
    responses={200: {"content": _PHOTO, "description": "The photo"}},
)
def photo(user_id: UUID, access: Member, db: Db) -> Response:
    """Return the photo of a member."""
    row = db.get(TeamProfile, (access.team.id, user_id))
    if row is None or row.photo is None:
        raise not_found()
    return Response(row.photo, media_type=media_type(row.photo))
