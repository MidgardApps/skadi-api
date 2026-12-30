"""The small question that shows whether a model works."""

import pytest

from admins import keeper
from kit import Town
from skadi.llm import choice
from skadi.llm.models import ModelChoice
from thinker import Thinker, choose, chosen, with_model


@pytest.mark.parametrize(
    ("reply", "fails", "state", "said"),
    [
        ('{"town": "Faro"}', "", "works", " ms"),
        ('```json\n{"town": "FARO"}\n```', "", "works", " ms"),
        ('{"town": "Porto"}', "", "failed", "wrong"),
        ("{}", "", "failed", "wrong"),
        ("Faro", "", "failed", "unreadable"),
        ("", "HTTP 401", "failed", "HTTP 401"),
    ],
)
def test_the_test_says_whether_the_model_works(
    town: Town, reply: str, fails: str, state: str, said: str
) -> None:
    """The worker asks, because the API has no way to the internet."""
    thinker = Thinker(reply=reply, fails=fails)
    admin = keeper(with_model(town, thinker))
    choose(admin)
    admin.person.call("POST", "/admin/model/test", None, 202)
    assert (chosen(admin).test_state, len(thinker.heard)) == ("waiting", 0)
    admin.town.work()
    seen = chosen(admin)
    assert (seen.test_state, seen.tested_at, seen.calls_today) == (state, town.world.now, 1)
    assert seen.test_note.endswith(said)


def test_a_new_choice_ends_the_test_of_the_old_one(town: Town) -> None:
    """The answer of the old model says nothing about the new one."""
    thinker = Thinker()
    admin = keeper(with_model(town, thinker))
    choose(admin)
    admin.person.call("POST", "/admin/model/test", None, 202)

    def change() -> None:
        """Choose again while the model thinks."""
        with town.app.sessions() as db:
            db.get_one(ModelChoice, choice.USE).test_state = "none"
            db.commit()

    thinker.meanwhile = change
    admin.town.work()
    assert (chosen(admin).test_state, len(thinker.heard)) == ("none", 1)
