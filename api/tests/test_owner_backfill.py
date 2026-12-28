"""The migration that gives every team an owner."""

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, text
from sqlalchemy.exc import IntegrityError

from kit import Town
from people import Json

_ADMIN: Json = {"role": "admin"}
_OWNERS = text("SELECT users.alias FROM teams JOIN users ON users.id = teams.owner_id")


def test_the_oldest_admin_gets_the_team(town: Town, clean: Engine) -> None:
    """Also when the migration starts again after it stopped halfway."""
    ana, rui = town.person("Ana"), town.person("Rui")
    team = town.team(ana)
    town.pass_time(hours=1)
    ana.call("POST", f"{team}/invitations", {"email": rui.email, **_ADMIN}, 201)
    rui.call("POST", "/invitations/accept", {"token": town.link(rui.email)})
    config = Config("alembic.ini")
    command.downgrade(config, "0013")
    command.upgrade(config, "0014")
    with clean.begin() as link:
        assert link.execute(_OWNERS).all() == []
        link.execute(text("CREATE INDEX ix_teams_owner_id ON teams (owner_id)"))
    command.upgrade(config, "head")
    with clean.connect() as link:
        assert link.execute(_OWNERS).scalars().all() == ["Ana"]


def test_a_missing_owner_is_filled_before_it_is_required(town: Town, clean: Engine) -> None:
    """Release 1.3.0 could still write a team without one."""
    ana = town.person("Ana")
    town.team(ana)
    config = Config("alembic.ini")
    command.downgrade(config, "0019")
    with clean.begin() as link:
        link.execute(text("UPDATE teams SET owner_id = NULL"))
    command.upgrade(config, "head")
    with clean.connect() as link:
        assert link.execute(_OWNERS).scalars().all() == ["Ana"]
        with pytest.raises(IntegrityError):
            link.execute(text("UPDATE teams SET owner_id = NULL"))
