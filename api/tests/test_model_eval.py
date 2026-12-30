"""Evaluation set of the question about columns (APP-LLM-001). It runs without a network.

A new prompt, another model that is suggested, or a new check has to pass it. The cases are invented.
"""

from pathlib import Path

import pytest
from pydantic import BaseModel

from admins import keeper
from kit import Town
from list_kit import table
from skadi.lists.columns import Columns
from skadi.lists.job import source_of
from skadi.lists.sites import Listing
from skadi.lists.visits import Reading
from thinker import Thinker, choose, with_model


class _First(BaseModel):
    """The first runner of a list."""

    name: str
    seconds: int
    rank: int


class _Case(BaseModel):
    """A list, what the model said, and what has to come out. Nothing, for a wrong answer."""

    name: str
    titles: list[str]
    rows: list[list[str]]
    answer: str
    first: _First | None


class _Cases(BaseModel):
    """The evaluation set."""

    about: str
    cases: list[_Case]


_SET = _Cases.model_validate_json(Path(__file__).with_name("model_cases.json").read_bytes())


@pytest.mark.parametrize("case", _SET.cases, ids=lambda case: case.name)
def test_an_answer_gives_the_right_runner_or_nothing(town: Town, case: _Case) -> None:
    """A wrong answer costs a list, and never gives somebody a wrong result."""
    thinker = Thinker(case.answer)
    admin = keeper(with_model(town, thinker))
    choose(admin, daily_calls=5)
    reading = Reading()
    lists = Columns(source_of(admin.town.app), reading)
    lines = lists.lines(Listing("https://example.org/x"), table(case.titles, case.rows))
    (heard,) = thinker.heard
    for row in case.rows:
        assert not [word for word in " ".join(row).split() if len(word) > 3 and word in heard.text]
    if case.first is None:
        assert (lines, reading.unread) == ([], True)
        return
    first = lines[0]
    assert _First.model_validate(first, from_attributes=True) == case.first
    assert len(lines) == len(case.rows)
