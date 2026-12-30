"""Database and client fixtures backed by the Compose Postgres service."""

# A fixture takes the name of the fixture it depends on.
# pylint: disable=redefined-outer-name

import os
from collections.abc import Iterator
from unittest.mock import patch

import psycopg
import pytest
from alembic import command
from alembic.config import Config
from argon2 import PasswordHasher
from hypothesis import settings as hypothesis_settings
from pydantic import SecretStr
from sqlalchemy import Engine, text

from databases import own_database
from given_page import Given, make_given
from kit import Town, World
from list_race import ListRace, make_race
from scene import Scene, make_scene
from server import serve
from skadi.app import create_app
from skadi.auth import passwords
from skadi.config import Settings
from skadi.db import make_engine, make_sessions
from skadi.deps import Context

# A fixed seed makes a failing example repeat on every run (PY-TEST-004).
hypothesis_settings.register_profile("ci", derandomize=True)


def _database_url() -> str:
    """Use DATABASE_URL, or the first host that accepts the test database.

    The hosted workflow runs pytest in a container, which reaches the port
    published by Compose as host.docker.internal.
    """
    for host in ("127.0.0.1", "host.docker.internal"):
        address = f"skadi:skadi@{host}:54331/skadi"
        try:
            with psycopg.connect(f"postgresql://{address}", connect_timeout=2):
                return f"postgresql+psycopg://{address}"
        except psycopg.Error:
            continue
    raise RuntimeError("start the test database: docker compose -f docker-compose.test.yml up")


@pytest.fixture(scope="session", autouse=True)
def service_hash() -> Iterator[str]:
    """A hash of the service. The tests hash with little work, because that is most of their time."""
    quick = PasswordHasher(time_cost=1, memory_cost=8, parallelism=1)
    made = passwords.NOBODY
    with (
        patch.object(passwords, "_HASHER", quick),
        patch.object(passwords, "NOBODY", quick.hash("nobody")),
    ):
        yield made


@pytest.fixture(scope="session")
def settings() -> Iterator[Settings]:
    """Settings of the test process."""
    with own_database(os.environ.get("DATABASE_URL") or _database_url()) as url:
        os.environ["DATABASE_URL"] = url
        yield Settings(
            database_url=url,
            session_secret=SecretStr("s" * 32),
            audit_secret=SecretStr("a" * 32),
            public_url="https://testserver",
        )


@pytest.fixture(scope="session")
def engine(settings: Settings) -> Iterator[Engine]:
    """Migrated database."""
    built = make_engine(settings)
    command.upgrade(Config("alembic.ini"), "head")
    yield built
    built.dispose()


@pytest.fixture
def clean(engine: Engine) -> Engine:
    """Database without rows."""
    with engine.begin() as connection:
        names = connection.execute(
            text(
                "SELECT quote_ident(tablename) FROM pg_tables "
                "WHERE schemaname = 'public' AND tablename <> 'alembic_version'"
            )
        ).scalars()
        tables = ", ".join(names)
        if tables:
            connection.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))
    return engine


@pytest.fixture
def migrations(clean: Engine) -> Iterator[Config]:
    """Steps of the schema; the tests after them get connections without an old statement."""
    yield Config("alembic.ini")
    clean.dispose()


@pytest.fixture
def town(clean: Engine, settings: Settings) -> Town:
    """Application with an empty database, a test clock, and a mailbox."""
    world = World()
    app = Context(
        settings, make_sessions(clean), world.send, world.calendar.fetch, world.push, world.clock
    )
    return Town(create_app(settings, app), app, world)


@pytest.fixture
def scene(town: Town) -> Scene:
    """Everything up to the decision to share."""
    return make_scene(town)


@pytest.fixture
def listed(town: Town) -> ListRace:
    """A race in three days, whose page of results is known."""
    return make_race(town)


@pytest.fixture
def given(listed: ListRace) -> Given:
    """A race that is over, and a page that the athlete gives."""
    return make_given(listed)


@pytest.fixture
def address() -> Iterator[str]:
    """Address of a server on this machine."""
    yield from serve()
