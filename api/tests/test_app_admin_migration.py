"""The migration of 1.14.0, with rows of before and after it."""

from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, text

from devices_2 import NewDevice
from kit import Town
from new_device import news
from people import Json
from skadi.vault.key_routes import KeyView
from skadi.vault.own_routes import VaultView

_LEFT = text(
    "SELECT (SELECT count(*) FROM team_keys), (SELECT count(*) FROM team_key_wraps), "
    "(SELECT count(*) FROM user_vaults)"
)


def test_an_old_account_hears_about_its_next_new_browser(
    town: Town, clean: Engine, migrations: Config
) -> None:
    """It signed in before, although nobody wrote down where."""
    ana, rui = town.person("Ana"), town.visitor()
    waiting: Json = {"email": "rui@example.org", "password": "uma palavra comprida"}
    rui.call("POST", "/auth/register", waiting, 202)
    command.downgrade(migrations, "0024")
    command.upgrade(migrations, "head")
    with clean.connect() as link:
        found = link.execute(text("SELECT user_id FROM known_devices")).scalars().all()
    assert found == [ana.id]
    other = town.visitor()
    other.email = ana.email
    other.sign_in()
    # The mail for the other account is due at the same instant, in any order.
    assert len(news(town)) == 1


def test_the_way_back_drops_what_nobody_could_open(
    town: Town, clean: Engine, migrations: Config
) -> None:
    """The release before does not know protocol 2. A vault keeps its first key."""
    ana = NewDevice(town, town.person("Ana"))
    team = town.team(ana.person)
    ana.save_both()
    _, body = ana.key_body(team)
    ana.person.post_json(f"{team}/key", body, 201)
    command.downgrade(migrations, "0024")
    with clean.connect() as link:
        found = link.execute(_LEFT).one()
    assert tuple(found) == (0, 0, 1)
    command.upgrade(migrations, "head")
    assert ana.person.get(f"{team}/key", KeyView).version == 0
    assert ana.person.get("/me/vault", VaultView).kem_public_key is None
