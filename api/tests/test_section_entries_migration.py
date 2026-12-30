"""The migration that lets two sections have the same race."""

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, inspect

from kit import Town
from skadi.season.views import SeasonRace
from two_sections import shared


def _key(engine: Engine) -> list[str]:
    """Return the columns of the only unique constraint of the season."""
    (found,) = inspect(engine).get_unique_constraints("team_races")
    return found["column_names"]


def test_the_way_back_stops_at_a_race_of_two_sections(
    town: Town, clean: Engine, migrations: Config
) -> None:
    """People settle the race first, because the terms of one section would be lost."""
    club = shared(town)
    with pytest.raises(RuntimeError, match="1 races have an entry for more than one section"):
        command.downgrade(migrations, "0026")
    assert _key(clean) == ["team_id", "race_id", "section_id"]
    club.ze.call("DELETE", club.race, None, 204)
    command.downgrade(migrations, "0026")
    assert _key(clean) == ["team_id", "race_id"]
    command.upgrade(migrations, "head")
    assert str(club.ana.get(club.race, SeasonRace).entry_id) == club.of_trail
