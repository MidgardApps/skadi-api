"""Routes of the team key."""

from typing import Annotated

from fastapi import APIRouter
from pydantic import Field

from skadi.deps import App, Db
from skadi.fields import Body
from skadi.refunds.keep import tell_again
from skadi.teams.access import Admin, Member
from skadi.teams.queries import lock_team
from skadi.vault.documents import KemPublicKey, PublicKey, old_protocol
from skadi.vault.ending import retire
from skadi.vault.key_copies import check_new, pass_on, start
from skadi.vault.key_sight import show_key
from skadi.vault.key_views import KeyView, WrapBody, Wraps
from skadi.vault.models import TeamKey
from skadi.vault.sharing import ask_again

router = APIRouter(prefix="/api/v1/teams/{team_id}/key", tags=["vault"])


class KeyBody(Body):
    """A new version of the key, with a copy for each admin who has a vault."""

    version: Annotated[int, Field(ge=1)]
    public_key: PublicKey
    # With it, the key is one of protocol 2. A team never goes back to protocol 1.
    kem_public_key: KemPublicKey | None = None
    wraps: Wraps


@router.get("")
def get_key(access: Member, db: Db) -> KeyView:
    """Return the key that envelopes must use."""
    return show_key(db, access)


@router.post("", status_code=201)
def create_key(body: KeyBody, access: Admin, app: App, db: Db) -> KeyView:
    """Start a new version. Envelopes for the old one are deleted."""
    lock_team(db, access.team.id)
    newest = check_new(db, access, body.version, body.wraps)
    if newest is not None and newest.kem_public_key is not None and body.kem_public_key is None:
        raise old_protocol()
    retire(app, db, access.team.id)
    key = TeamKey(
        team_id=access.team.id,
        version=body.version,
        public_key=body.public_key,
        kem_public_key=body.kem_public_key,
        created_at=app.now(),
    )
    start(db, key, body.wraps)
    ask_again(app, db, access.team.id, body.version)
    tell_again(app, db, access.team.id, str(body.version))
    db.commit()
    return show_key(db, access)


@router.post("/{version}/wraps", status_code=204)
def give_key(version: int, body: WrapBody, access: Admin, db: Db) -> None:
    """Let another admin open envelopes. Only somebody who has the key can seal it."""
    lock_team(db, access.team.id)
    pass_on(db, access, version, body)
    db.commit()
