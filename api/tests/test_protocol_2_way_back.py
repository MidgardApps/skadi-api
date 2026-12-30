"""The way back to the release before protocol 2."""

import runpy

from pydantic import TypeAdapter
from sqlalchemy import func, select, text

from devices_2 import upgrade
from scene import Scene
from skadi.vault.models import Envelope

_MIGRATION: dict[str, object] = runpy.run_path("alembic/versions/r0025_app_admin.py")
_STATEMENTS = TypeAdapter(tuple[str, ...]).validate_python(_MIGRATION["_DROP_SEALED"])


def _left(scene: Scene) -> int | None:
    """Run what the migration deletes, and count the envelopes that stay."""
    with scene.town.app.sessions() as db:
        for statement in _STATEMENTS:
            db.execute(text(statement))
        db.commit()
        left: int | None = db.scalar(select(func.count()).select_from(Envelope))
        return left


def test_the_way_back_keeps_what_the_old_release_can_read(scene: Scene) -> None:
    """An envelope of protocol 1 stays, and one of protocol 2 goes."""
    scene.athlete.share(scene.race, scene.mine)
    assert _left(scene) == 1
    _, athlete, _ = upgrade(scene)
    athlete.person.post_json("/me/envelopes", athlete.envelope_both(scene.race, scene.mine), 201)
    assert _left(scene) == 0
