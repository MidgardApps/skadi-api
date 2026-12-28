"""The database of a test process."""

import os
from collections.abc import Iterator
from contextlib import contextmanager
from itertools import count

import psycopg
from psycopg import sql
from sqlalchemy import make_url


def is_mutant() -> bool:
    """Whether this process tests one mutant of `mutmut run --max-children`."""
    return "__mutmut_" in os.environ.get("MUTANT_UNDER_TEST", "")


def _slot(connection: psycopg.Connection) -> str:
    """Take the first free number. The lock ends with the connection, also when the process dies."""
    for number in count():
        row = connection.execute("SELECT pg_try_advisory_lock(%s)", (number,)).fetchone()
        if row and row[0]:
            return f"mutant{number}"
    raise AssertionError("count() does not end")


@contextmanager
def own_database(url: str) -> Iterator[str]:
    """Give each process of `pytest -n`, and each mutant, an empty database of its own."""
    worker = os.environ.get("PYTEST_XDIST_WORKER")
    if worker is None and not is_mutant():
        yield url
        return
    address = make_url(url)
    plain = address.set(drivername="postgresql").render_as_string(hide_password=False)
    with psycopg.connect(plain, autocommit=True) as connection:
        name = f"{address.database}_{worker or _slot(connection)}"
        for step in ("DROP DATABASE IF EXISTS {} WITH (FORCE)", "CREATE DATABASE {}"):
            connection.execute(sql.SQL(step).format(sql.Identifier(name)))
        yield address.set(database=name).render_as_string(hide_password=False)
