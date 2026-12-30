"""The schema of an answer, and how an answer is read."""

import json

from pydantic import BaseModel

from skadi.lists.roles import ColumnRoles
from skadi.llm.wire import read_answer, wire_schema


class _Inner(BaseModel):
    """Something inside of an answer."""

    title: str = ""


class _Outer(BaseModel):
    """An answer with every kind of field."""

    title: str
    inner: list[_Inner] = []
    count: int | None = None


def test_the_schema_has_only_what_providers_accept() -> None:
    """A field that is called title stays, and one that can be empty is not required."""
    schema = wire_schema(_Outer)
    assert schema == {
        "type": "object",
        "$defs": {
            "_Inner": {
                "type": "object",
                "properties": {"title": {"type": "string"}},
                "required": ["title"],
                "additionalProperties": False,
            }
        },
        "properties": {
            "title": {"type": "string"},
            "inner": {"type": "array", "items": {"$ref": "#/$defs/_Inner"}},
            "count": {"type": "integer"},
        },
        "required": ["title", "inner"],
        "additionalProperties": False,
    }
    text = json.dumps(wire_schema(ColumnRoles))
    assert "minItems" not in text and "description" not in text


def test_a_null_is_a_missing_field() -> None:
    """Some providers write every field."""
    raw = '```json\n{"title": "a", "inner": [null, {"title": null}], "count": null}\n```'
    assert read_answer(raw, _Outer) == _Outer(title="a", inner=[_Inner()])
