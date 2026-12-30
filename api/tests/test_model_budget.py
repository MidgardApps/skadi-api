"""How often a model is asked, and with which key."""

import pytest

from admins import keeper
from kit import Town
from skadi.llm import choice
from skadi.llm.transport import ModelError
from thinker import KEY, QUESTION, Thinker, choose, chosen, with_model


def test_the_budget_ends_and_starts_again_the_next_day(town: Town) -> None:
    """An answer that is lost was paid for too."""
    thinker = Thinker(reply="olá")
    admin = keeper(with_model(town, thinker))
    choose(admin)
    app = admin.town.app
    assert choice.ask(app, QUESTION) == "olá"
    thinker.fails = "HTTP 500"
    with pytest.raises(ModelError, match="HTTP 500"):
        choice.ask(app, QUESTION)
    with pytest.raises(ModelError, match="^budget$"):
        choice.ask(app, QUESTION)
    assert (len(thinker.heard), chosen(admin).calls_today) == (2, 2)
    profile = thinker.profiles[0]
    assert (profile.provider, profile.model) == ("gemini", "gemini-x")
    assert profile.key.get_secret_value() == KEY
    assert KEY not in repr(profile)
    thinker.fails = ""
    town.pass_time(days=1)
    assert choice.ask(app, QUESTION) == "olá"


def test_a_limit_of_zero_asks_nothing(town: Town) -> None:
    """An app admin can stop the questions and keep the key."""
    thinker = Thinker()
    admin = keeper(with_model(town, thinker))
    choose(admin, daily_calls=0)
    with pytest.raises(ModelError, match="^budget$"):
        choice.ask(admin.town.app, QUESTION)
    assert not thinker.heard
