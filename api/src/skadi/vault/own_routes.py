"""Routes of the own vault: public key, completeness, and the encrypted backup."""

from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter
from pydantic import BaseModel, Field
from sqlalchemy import delete

from skadi.auth.caller import Caller
from skadi.deps import App, Db
from skadi.errors import ApiError
from skadi.fields import Body
from skadi.vault.audit import lock_athlete
from skadi.vault.documents import Digest, FieldName, KemPublicKey, PublicKey, VaultBackup
from skadi.vault.models import SectionKeyWrap, TeamKeyWrap, UserVault

router = APIRouter(prefix="/api/v1/me/vault", tags=["vault"])


class VaultBody(Body):
    """The state of the vault after a change on a device."""

    # Revision that the device changed. Zero creates the vault.
    based_on: Annotated[int, Field(ge=0)]
    revision: Annotated[int, Field(ge=1)]
    public_key: PublicKey
    # The key of protocol 2. A client that does not know it leaves the stored one alone.
    kem_public_key: KemPublicKey | None = None
    checksum: Digest
    filled_fields: Annotated[list[FieldName], Field(max_length=13)]
    backup: VaultBackup | None = None


class VaultView(BaseModel):
    """What the server holds of the vault."""

    revision: int
    public_key: str
    kem_public_key: str | None
    checksum: str
    filled_fields: list[str]
    backup: VaultBackup | None
    updated_at: datetime


def _view(row: UserVault) -> VaultView:
    """Show the vault to its owner."""
    return VaultView(
        revision=row.revision,
        public_key=row.public_key,
        kem_public_key=row.kem_public_key,
        checksum=row.checksum,
        filled_fields=row.filled_fields,
        backup=VaultBackup.model_validate_json(row.backup) if row.backup else None,
        updated_at=row.updated_at,
    )


@router.get("")
def get_vault(caller: Caller, db: Db) -> VaultView | None:
    """Return the vault, or nothing when there is none yet."""
    row = db.get(UserVault, caller.user.id)
    return _view(row) if row else None


def _check_backup(body: VaultBody, caller: Caller) -> None:
    """Refuse a backup of another account or another revision."""
    own = body.backup is None or (
        body.backup.user_id == caller.user.id and body.backup.revision == body.revision
    )
    if body.revision <= body.based_on or not own:
        raise ApiError(422, "invalid_vault", "Esta cópia do cofre não é válida.")


def _forget_copies(db: Db, user_id: UUID) -> None:
    """Delete the copies of the keys that only the old vault could open."""
    for table in (TeamKeyWrap, SectionKeyWrap):
        db.execute(delete(table).where(table.user_id == user_id))


def _change_keys(db: Db, row: UserVault, body: VaultBody) -> None:
    """Store new public keys. Nobody can open what was sealed to the old ones."""
    kem = body.kem_public_key
    if row.public_key == body.public_key:
        # A key of protocol 2 does not go away. Then team keys would go back to protocol 1.
        kem = kem or row.kem_public_key
    replaced = row.kem_public_key is not None and row.kem_public_key != kem
    if row.public_key != body.public_key or replaced:
        _forget_copies(db, row.user_id)
    row.public_key, row.kem_public_key = body.public_key, kem


@router.put("")
def put_vault(body: VaultBody, caller: Caller, app: App, db: Db) -> VaultView:
    """Store the state of the vault. A device with an old copy has to read first."""
    _check_backup(body, caller)
    # Two devices can create the vault at once, and there is no row to lock yet.
    lock_athlete(db, caller.user.id)
    row = db.get(UserVault, caller.user.id, with_for_update=True)
    if body.based_on != (row.revision if row else 0):
        raise ApiError(409, "vault_changed", "O cofre mudou noutro dispositivo.")
    if row is None:
        row = UserVault(user_id=caller.user.id, public_key=body.public_key)
        db.add(row)
    _change_keys(db, row, body)
    row.revision, row.checksum = body.revision, body.checksum
    row.filled_fields = sorted(body.filled_fields)
    row.backup = body.backup.model_dump_json(exclude_none=True) if body.backup else None
    row.updated_at = app.now()
    db.commit()
    return _view(row)


@router.delete("", status_code=204)
def delete_vault(caller: Caller, db: Db) -> None:
    """Forget the vault and its backup. The copy on the device stays."""
    _forget_copies(db, caller.user.id)
    db.execute(delete(UserVault).where(UserVault.user_id == caller.user.id))
    db.commit()
