"""A value that no column can hold is refused, and never ends in an internal error.

The attack test of 2026-12-29 got one with `GET /me/audit?after=9223372036854775808`, and with a NUL
character in the address of an invitation.
"""

import json
import logging
from collections.abc import Iterator
from pathlib import Path

import pytest

from jsonkit import doc
from kit import Town
from people import Json, plain
from skadi.history.lines import PastRaceBody

type Node = dict[str, Node] | list[Node] | str | int | float | bool | None

_DOCUMENT = Path(__file__).resolve().parents[1] / "openapi.json"
_LARGEST = 2**63 - 1


def _obj(node: Node) -> dict[str, Node]:
    """Narrow a node to an object."""
    assert isinstance(node, dict)
    return node


def _limited(node: dict[str, Node]) -> bool:
    """Tell whether a schema is no free number, or one with both limits."""
    if node.get("type") != "integer" or "enum" in node or "const" in node:
        return True
    top, bottom = node.get("maximum"), node.get("minimum")
    return isinstance(top, int | float) and top <= _LARGEST and isinstance(bottom, int | float)


def _reach(node: Node, schemas: dict[str, Node], seen: set[str]) -> Iterator[dict[str, Node]]:
    """Yield every object in a schema, and in the schemas that it names."""
    if isinstance(node, list):
        for part in node:
            yield from _reach(part, schemas, seen)
    if not isinstance(node, dict):
        return
    yield node
    target = node.get("$ref")
    if isinstance(target, str) and target not in seen:
        seen.add(target)
        yield from _reach(schemas[target.rsplit("/", 1)[-1]], schemas, seen)
    for part in node.values():
        yield from _reach(part, schemas, seen)


def test_every_number_of_a_request_has_limits() -> None:
    """Read from the published document, so a new field is in this test at once."""
    document: Node = json.loads(_DOCUMENT.read_text(encoding="utf-8"))
    schemas = _obj(_obj(_obj(document)["components"])["schemas"])
    found = []
    for path, methods in _obj(_obj(document)["paths"]).items():
        for method, route in _obj(methods).items():
            for part in ("parameters", "requestBody"):
                where = f"{method} {path} {part}"
                asked = _reach(_obj(route).get(part), schemas, set())
                found += [f"{where}: {one}" for one in asked if not _limited(one)]
    assert found == []


def test_a_number_that_is_too_large_is_an_invalid_request(town: Town) -> None:
    """The largest one that fits works."""
    ana = town.person("Ana")
    assert ana.refused("GET", f"/me/audit?after={2**63}", status=422) == "invalid_request"
    ana.call("GET", f"/me/audit?after={2**31 - 1}")


def test_an_address_with_a_control_character_is_an_invalid_request(town: Town) -> None:
    """It would go into a mail."""
    ana = town.person("Ana")
    team = town.team(ana)
    for sign in ("\0", "\x01", "\x7f"):
        invited: Json = {"email": f"rui{sign}@example.org"}
        assert ana.refused("POST", f"{team}/invitations", invited, 422) == "invalid_request"


def test_a_text_that_no_column_can_hold_is_an_invalid_request(
    town: Town, caplog: pytest.LogCaptureFixture
) -> None:
    """PostgreSQL holds no NUL character. Nothing is stored, and the log does not repeat the text."""
    ana = town.person("Ana")
    path = f"{town.team(ana)}/history"
    past = PastRaceBody(year=2025, name="Trail", athletes=3, notes="secret\0")
    with caplog.at_level(logging.DEBUG):
        reply = ana.http.request(
            "POST",
            f"/api/v1{path}",
            json={"rows": [plain(past)]},
            headers={"x-csrf-token": ana.csrf},
        )
    assert (reply.status_code, doc(reply)["code"]) == (422, "invalid_request")
    assert ana.call("GET", path).json() == []
    said = [record.getMessage() for record in caplog.records if record.name == "skadi"]
    assert len(said) == 1
    assert "unstorable_value" in said[0]
    assert "secret" not in caplog.text
