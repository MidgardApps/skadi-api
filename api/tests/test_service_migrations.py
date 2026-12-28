"""Startup checks, health, errors, and logs."""

from pathlib import Path

from alembic import command
from alembic.config import Config


def test_migrations_go_down_and_up(migrations: Config) -> None:
    """Every revision can be undone, and the tables match the models."""
    command.downgrade(migrations, "base")
    command.upgrade(migrations, "head")
    command.check(migrations)


def test_migrations_wait_for_a_lock_only_a_short_time() -> None:
    """SQL-MIG-002: the session of every migration and the newest revision set lock_timeout."""
    root = Path(__file__).parents[1] / "alembic"
    assert "SET lock_timeout" in (root / "env.py").read_text(encoding="utf-8")
    assert "lock_timeout = '5s'" in (root / "versions" / "r0010_pin_citext.py").read_text("utf-8")
