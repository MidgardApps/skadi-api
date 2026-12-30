"""The migration of 1.16.0, with rows of before it."""

from alembic import command
from alembic.config import Config
from sqlalchemy import ColumnClause, Connection, Engine, Text, column, select, table, text, update

from kit import Town
from people import plain
from season import choose
from sections import add, of_section
from skadi.scoring.presets import presets
from skadi.scoring.rules import Interest, Scoring

_DOCUMENTS = (column("document", Text()), column("document", Text()))
_SETTINGS = (table("team_scorings", _DOCUMENTS[0]), table("section_scorings", _DOCUMENTS[1]))


def _of_before(document: str) -> str:
    """Write what 1.15.0 wrote for a club with road and trail."""
    named = document.replace('"preset":"road"', '"preset":"mixed"')
    return named.replace('"priority":0.0', '"priority":0.2')


def _stored(link: Connection, document: ColumnClause[str]) -> str:
    """Read the only criteria of a table."""
    return link.execute(select(document)).scalar_one()


def test_stored_criteria_keep_their_numbers(town: Town, clean: Engine, migrations: Config) -> None:
    """The preset for road and trail becomes the own one, and the share of the priority goes."""
    ana = town.person("Ana")
    team = town.team(ana)
    road = presets()[1]
    ana.put_json(f"{team}/scoring", plain(road), 200)
    section = add(ana, team, "Estrada e trail", "other")
    race = choose(town, ana, team, terms=of_section(section))
    command.downgrade(migrations, "0025")
    with clean.begin() as link:
        for settings, document in zip(_SETTINGS, _DOCUMENTS, strict=True):
            old = _of_before(_stored(link, document))
            link.execute(update(settings).values(document=old))
        link.execute(text("UPDATE team_races SET priority = 2, quality = -1"))
        before = _stored(link, _DOCUMENTS[0])
    assert '"preset":"mixed"' in before
    assert '"priority":0.2' in before
    command.upgrade(migrations, "head")
    with clean.connect() as link:
        for document in _DOCUMENTS:
            stored = _stored(link, document)
            assert '"preset":"own"' in stored
            assert '"priority":0,' in stored
    for place in (team, section):
        found = ana.get(f"{place}/scoring", Scoring)
        assert found.preset == "own"
        assert found.criteria == road.criteria
    assert any(isinstance(rule, Interest) for rule in road.criteria)
    ana.call("GET", race)
