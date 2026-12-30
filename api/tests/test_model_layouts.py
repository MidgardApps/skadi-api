"""What the columns of a list hold, in the words of a model."""

import pytest
from sqlalchemy import select

from admins import keeper
from kit import Town
from list_kit import clock, runner
from model_question import masked_list
from people import Person
from skadi.lists.layout import LayoutQuestion
from skadi.lists.roles import ColumnRoles
from skadi.llm.layouts import answer
from skadi.llm.models import ListLayout
from skadi.results.layout_routes import LayoutState
from thinker import Thinker, choose, with_model

GOOD = '{"name": [1], "time": 2, "rank": 0}'


def _ready(town: Town, thinker: Thinker) -> tuple[Town, Person, str]:
    """Return a town with a model, an admin of a team, and the team."""
    ready = with_model(town, thinker)
    admin = keeper(ready)
    choose(admin, daily_calls=5)
    ana = ready.person("Ana")
    return ready, ana, ready.team(ana)


def _ask(ana: Person, team: str, question: LayoutQuestion) -> LayoutState:
    """Ask like the browser."""
    reply = ana.post_json(f"{team}/results/layouts", question.model_dump(mode="json"), 200)
    return LayoutState.model_validate_json(reply)


def test_the_worker_asks_once_for_each_kind_of_list(town: Town) -> None:
    """The browser asks again after some seconds, and the next list needs no model."""
    thinker = Thinker(GOOD)
    ready, ana, team = _ready(town, thinker)
    assert _ask(ana, team, masked_list()) == LayoutState(state="waiting", columns=None)
    assert _ask(ana, team, masked_list()).state == "waiting"
    ready.work()
    known = _ask(ana, team, masked_list(("# ", "quem", "t")))
    assert known.columns == ColumnRoles(name=[1], time=2, rank=0)
    assert answer(ready.app, masked_list()) == known.columns
    assert len(thinker.heard) == 1


def test_no_name_goes_to_the_model(town: Town) -> None:
    """Only titles and masked values."""
    thinker = Thinker(GOOD)
    ready, _, _ = _ready(town, thinker)
    answer(ready.app, masked_list())
    (heard,) = thinker.heard
    assert '"shapes": ["Aaaaa Aaaa"' in heard.text
    for part in (*runner(1).split(), *runner(2).split(), clock(1)):
        assert part not in heard.text + heard.prompt


@pytest.mark.parametrize(
    ("reply", "fails"),
    [
        ("no json", ""),
        ('{"name": [0], "time": 2}', ""),
        ("", "HTTP 429"),
    ],
)
def test_a_wrong_answer_is_forgotten_after_an_hour(town: Town, reply: str, fails: str) -> None:
    """Then the next list asks again."""
    thinker = Thinker(reply, fails)
    ready, ana, team = _ready(town, thinker)
    _ask(ana, team, masked_list())
    ready.work()
    assert _ask(ana, team, masked_list()) == LayoutState(state="failed", columns=None)
    thinker.reply, thinker.fails = GOOD, ""
    ready.pass_time(hours=2)
    ready.work()
    assert _ask(ana, team, masked_list()).state == "waiting"
    ready.work()
    assert _ask(ana, team, masked_list()).state == "known"
    ready.pass_time(hours=2)
    ready.work()
    with ready.app.sessions() as db:
        assert [row.state for row in db.scalars(select(ListLayout))] == ["known"]
