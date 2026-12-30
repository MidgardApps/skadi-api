"""Copies of the private key of a team or of a section: who may get one."""

from uuid import UUID

from sqlalchemy.orm import Session

from skadi.errors import ApiError
from skadi.teams.access import Access
from skadi.vault.documents import old_protocol
from skadi.vault.key_sight import AnyKey, admins_of, copies
from skadi.vault.key_views import WrapBody
from skadi.vault.models import SectionKey, SectionKeyWrap, TeamKeyWrap
from skadi.vault.target import key_of


def start(db: Session, key: AnyKey, wraps: list[WrapBody]) -> None:
    """Store a new version with its copies."""
    db.add(key)
    db.flush()
    add_wraps(db, key, wraps)


def _check_wrap(key: AnyKey, wrap: WrapBody, kem_public_key: str | None) -> None:
    """Refuse a copy that only one secret protects: it would weaken the whole key."""
    if not wrap.sealed.fits(key.kem_public_key):
        raise old_protocol()
    if key.kem_public_key is not None and kem_public_key is None:
        raise ApiError(409, "vault_too_old", "Este administrador tem de abrir o cofre primeiro.")


def add_wraps(db: Session, key: AnyKey, wraps: list[WrapBody]) -> None:
    """Store the copies. Only admins can get one, and only with the protocol of the key."""
    section_id = key.section_id if isinstance(key, SectionKey) else None
    admins = admins_of(db, key.team_id, section_id, {})
    known = {row.user_id: row.kem_public_key for row in admins if row.public_key}
    if not {item.user_id for item in wraps} <= set(known):
        raise ApiError(422, "not_an_admin", "A chave só pode ir para administradores com cofre.")
    for item in wraps:
        _check_wrap(key, item, known[item.user_id])
    for item in wraps:
        db.merge(_wrap(key, item))


def _wrap(key: AnyKey, item: WrapBody) -> TeamKeyWrap | SectionKeyWrap:
    """Build the row of a copy."""
    sealed = item.sealed.model_dump_json()
    if isinstance(key, SectionKey):
        return SectionKeyWrap(
            section_id=key.section_id, version=key.version, user_id=item.user_id, sealed=sealed
        )
    return TeamKeyWrap(
        team_id=key.team_id, version=key.version, user_id=item.user_id, sealed=sealed
    )


def check_new(
    db: Session, access: Access, version: int, wraps: list[WrapBody], section_id: UUID | None = None
) -> AnyKey | None:
    """Refuse a version that is not the next one, or that its maker could not open."""
    newest = key_of(db, access.team.id, section_id)
    if version != (newest.version if newest else 0) + 1:
        raise ApiError(409, "key_changed", "Outro administrador já criou uma chave.")
    # Without an own copy nobody could open the key or pass it on.
    if access.user.id not in {item.user_id for item in wraps}:
        raise ApiError(422, "own_copy_missing", "Falta a tua cópia da chave.")
    return newest


def pass_on(
    db: Session, access: Access, version: int, body: WrapBody, section_id: UUID | None = None
) -> None:
    """Store a copy for another admin. Only somebody who has the key can seal it."""
    newest = key_of(db, access.team.id, section_id)
    if newest is None or newest.version != version or newest.retired_at is not None:
        raise ApiError(409, "key_changed", "Esta chave já não está em uso.")
    if access.user.id not in copies(db, newest):
        raise ApiError(403, "no_key", "Só quem tem a chave a pode partilhar.")
    add_wraps(db, newest, [body])
