"""Two equal requests at the same instant, like a double click on a slow line.

The attack test of 2026-12-29 got an internal error from the vote and from the calendar address.
"""

import re
import threading
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import dataclass

import pytest
from sqlalchemy import Engine, event, func, select, table

import reference as ref
from custom import custom
from kit import Town
from people import Json, Person, plain
from skadi.catalog.views import RaceView
from skadi.scoring.presets import presets
from vaults import new_key

_INSERT = re.compile(r"INSERT INTO (\w+)")


@contextmanager
def _meeting(engine: Engine, table: str) -> Iterator[None]:
    """Let nobody insert into a table before both requests want to, or before a short wait."""
    both = threading.Barrier(2, timeout=1)

    def before(_conn: object, _cursor: object, statement: str, *_: object) -> None:
        found = _INSERT.match(statement)
        if found and found.group(1) == table:
            try:
                both.wait()
            except threading.BrokenBarrierError:
                # The other request waits for a lock, so it cannot come here.
                return

    event.listen(engine, "before_cursor_execute", before)
    try:
        yield
    finally:
        event.remove(engine, "before_cursor_execute", before)


@dataclass
class Click:
    """A request that somebody sends twice, and what both replies say."""

    method: str
    path: str
    body: object
    table: str
    statuses: tuple[int, int]


_VAULT: Json = {
    "based_on": 0,
    "revision": 1,
    "public_key": ref.b64(ref.public_bytes(new_key())),
    "checksum": ref.b64(ref.checksum(b"salt", {})),
    "filled_fields": [],
}

CLICKS = {
    "vote": Click("PUT", "{team}/races/{race}/vote", {"value": 2}, "votes", (204, 204)),
    "calendar": Click("POST", "/me/notices/calendar", None, "calendar_feeds", (200, 200)),
    "channels": Click(
        "PUT", "/me/notices/settings", {"mail": False}, "notice_settings", (200, 200)
    ),
    "scoring": Click("PUT", "{team}/scoring", plain(presets()[1]), "team_scorings", (200, 200)),
    "vault": Click("PUT", "/me/vault", _VAULT, "user_vaults", (200, 409)),
    "names": Click("PUT", "/me/result-names", {"names": ["Ana Sá"]}, "result_names", (204, 204)),
    "invitation": Click(
        "POST", "{team}/invitations", {"email": "rui@example.org"}, "invitations", (201, 201)
    ),
}


def _send(person: Person, click: Click, path: str) -> int:
    """Send the request and return the status."""
    headers = {"x-csrf-token": person.csrf}
    address = f"/api/v1{path}"
    return person.http.request(click.method, address, json=click.body, headers=headers).status_code


@pytest.mark.parametrize("name", CLICKS)
def test_the_second_click_waits_for_the_first(town: Town, engine: Engine, name: str) -> None:
    """Both get an answer that the app understands, and one row is stored."""
    click, ana = CLICKS[name], town.person("Ana")
    team = town.team(ana)
    race = ana.send("POST", f"{team}/races", custom(), RaceView, 201).id
    ana.call("PUT", f"{team}/season/{race}", {"stage": "candidate"})
    path = click.path.format(team=team, race=race)
    with _meeting(engine, click.table), ThreadPoolExecutor(2) as pool:
        replies = [pool.submit(_send, ana, click, path) for _ in range(2)]
        assert sorted(reply.result() for reply in replies) == list(click.statuses)
    with engine.connect() as connection:
        rows = connection.execute(select(func.count()).select_from(table(click.table))).scalar_one()
    assert rows == 1
