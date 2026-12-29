"""Who may create a team while only invited people have accounts."""

from collections.abc import Iterator

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, text

from kit import Town
from people import PHRASE, Json, Person
from skadi.auth import console
from skadi.auth.schemas import Me

_TEAM: Json = {"name": "Raposas"}
_ALLOWED = text("SELECT alias FROM users WHERE may_create_teams")


@pytest.fixture(name="ana")
def _ana(town: Town) -> Iterator[Person]:
    """Give Ana an account, and close the registration as the production stack does."""
    ana = town.person("Ana")
    town.app.settings.registration_open = False
    yield ana
    town.app.settings.registration_open = True


def test_only_somebody_who_is_allowed_creates_a_team(town: Town, ana: Person) -> None:
    """The operator gives the permission and takes it back. The team stays."""
    assert not ana.get("/auth/me", Me).may_create_teams
    assert ana.refused("POST", "/teams", _TEAM) == "team_not_allowed"
    console.run(town.app, ["allow-teams", " Ana@example.org"])
    assert ana.get("/auth/me", Me).may_create_teams
    ana.call("POST", "/teams", _TEAM, 201)
    console.run(town.app, ["deny-teams", "ana@example.org"])
    assert ana.refused("POST", "/teams", _TEAM) == "team_not_allowed"
    assert [team.name for team in ana.get("/auth/me", Me).teams] == ["Raposas"]


def test_an_account_from_the_command_line_may_create_a_team(town: Town, ana: Person) -> None:
    """It belongs to no team. A second invitation gives nothing to an account that exists."""
    console.run(town.app, ["invite", "rita@example.org"])
    console.run(town.app, ["invite", ana.email])
    rita = town.visitor()
    rita.email = "rita@example.org"
    proof: Json = {"token": town.link(rita.email), "password": PHRASE}
    rita.call("POST", "/auth/verify", proof, 204)
    rita.sign_in()
    rita.call("POST", "/teams", _TEAM, 201)
    assert not ana.get("/auth/me", Me).may_create_teams


def test_a_member_who_came_by_invitation_may_not(town: Town, ana: Person) -> None:
    """An invitation to a team gives no right to found another one."""
    console.run(town.app, ["allow-teams", ana.email])
    team = town.team(ana)
    ana.call("POST", f"{team}/invitations", {"email": "rui@example.org"}, 201)
    rui = town.visitor()
    rui.email = "rui@example.org"
    account: Json = {"token": town.link(rui.email), "password": PHRASE}
    rui.call("POST", "/invitations/register", account, 204)
    rui.sign_in()
    assert rui.refused("POST", "/teams", _TEAM) == "team_not_allowed"


def test_where_everybody_can_sign_up_everybody_may(town: Town) -> None:
    """A development computer needs no command for it."""
    ana = town.person("Ana")
    assert ana.get("/auth/me", Me).may_create_teams
    town.team(ana)


def test_the_owner_of_a_team_keeps_the_right(town: Town, clean: Engine, migrations: Config) -> None:
    """The migration looks at the teams that exist."""
    ana, rui = town.person("Ana"), town.person("Rui")
    town.team(ana, rui)
    command.downgrade(migrations, "0022")
    command.upgrade(migrations, "head")
    with clean.connect() as link:
        assert link.execute(_ALLOWED).scalars().all() == ["Ana"]
