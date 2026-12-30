"""The model that an app admin chooses: its key, its limit, and its test."""

import pytest

from admins import ACTIONS, keeper
from kit import Town
from skadi.admin.state_routes import ActionView
from skadi.llm import choice
from skadi.llm.models import ModelChoice
from skadi.llm.routes import ModelView
from skadi.llm.transport import ModelError
from thinker import KEY, QUESTION, choose, chosen


def test_nothing_is_chosen_at_first(town: Town) -> None:
    """Then no question goes out."""
    admin = keeper(town)
    seen = chosen(admin)
    assert (seen.provider, seen.model, seen.daily_calls, seen.calls_today) == (None, "", 10, 0)
    assert (seen.key_set_at, seen.key_unreadable, seen.test_state) == (None, False, "none")
    assert [one.code for one in seen.providers] == ["gemini", "anthropic", "openai"]
    assert admin.person.refused("POST", "/admin/model/test", None, 409) == "no_model"
    admin.person.call("POST", "/admin/model/forget", admin.proof(), 204)
    with pytest.raises(ModelError, match="^off$"):
        choice.ask(town.app, QUESTION)


def test_the_key_goes_in_and_never_comes_back(town: Town) -> None:
    """Not in the answer, and not in the database as text."""
    admin = keeper(town)
    body = admin.proof(provider="openai", model="m", daily_calls=1)
    assert admin.person.refused("PUT", "/admin/model", body, 409) == "key_needed"
    first = choose(admin)
    assert KEY not in first.model_dump_json()
    assert first.key_set_at == town.world.now
    with town.app.sessions() as db:
        row = db.get_one(ModelChoice, choice.USE)
        assert KEY.encode() not in row.sealed_key
    body = admin.proof(provider="gemini", model="gemini-y", daily_calls=3)
    kept = admin.person.send("PUT", "/admin/model", body, ModelView)
    assert (kept.model, kept.daily_calls, kept.key_set_at) == ("gemini-y", 3, first.key_set_at)
    # The key of one provider never goes to another.
    body = admin.proof(provider="anthropic", model="gemini-y", daily_calls=3)
    assert admin.person.refused("PUT", "/admin/model", body, 409) == "key_needed"
    admin.person.call("POST", "/admin/model/forget", admin.proof(), 204)
    assert chosen(admin).provider is None
    seen: list[ActionView] = ACTIONS.validate_json(
        admin.person.call("GET", "/admin/actions").content
    )
    assert [one.action for one in seen][:3] == ["model_forgotten", "model_chosen", "model_chosen"]


@pytest.mark.parametrize(
    ("change", "code"),
    [
        ({"model": "a b"}, "invalid_request"),
        ({"model": "../x"}, "invalid_request"),
        ({"provider": "https://example.org"}, "invalid_request"),
        ({"daily_calls": 1001}, "invalid_request"),
        ({"api_key": "short"}, "invalid_request"),
    ],
)
def test_a_wrong_choice_is_refused(town: Town, change: dict[str, str | int], code: str) -> None:
    """Nobody can send the key to an address of their own."""
    admin = keeper(town)
    good: dict[str, str | int] = {"provider": "gemini", "model": "m", "daily_calls": 1}
    body = admin.proof(**{**good, "api_key": KEY, **change})
    assert admin.person.refused("PUT", "/admin/model", body, 422) == code
