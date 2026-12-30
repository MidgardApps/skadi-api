"""The model that the deployment names, until an app admin chooses one."""

from dataclasses import replace

import pytest
from pydantic import SecretStr

from admins import Keeper, keeper
from kit import Town
from skadi.app import create_app
from skadi.llm import choice
from skadi.llm.models import ModelChoice
from skadi.llm.routes import ModelView
from skadi.llm.transport import ModelError
from thinker import KEY, QUESTION, Thinker, choose, chosen, with_model

_KEY = "made-up-key-of-the-deployment"


def _deploy(town: Town, thinker: Thinker, **change: str | int | SecretStr) -> Town:
    """Return the same town, whose environment has a key and what a test adds."""
    given = {"llm_default_api_key": SecretStr(_KEY), **change}
    app = with_model(town, thinker).app
    app = replace(app, settings=app.settings.model_copy(update=given))
    return Town(create_app(app.settings, app), app, town.world)


def _heard(thinker: Thinker) -> tuple[str, str, str]:
    """Return who was asked last, and with which key."""
    last = thinker.profiles[-1]
    return last.provider, last.model, last.key.get_secret_value()


def _save(admin: Keeper, **change: str | int) -> ModelView:
    """Choose without typing a key."""
    body = admin.proof(**{"provider": "gemini", "model": "other", "daily_calls": 3, **change})
    return admin.person.send("PUT", "/admin/model", body, ModelView)


def test_a_key_is_enough(town: Town) -> None:
    """The cheapest model reads the lists, ten times a day at most. The key is not shown."""
    thinker = Thinker(reply="ok")
    admin = keeper(_deploy(town, thinker))
    seen = chosen(admin)
    assert (seen.provider, seen.model) == ("gemini", "gemini-3.1-flash-lite")
    assert (seen.daily_calls, seen.key_set_at, seen.key_unreadable) == (10, None, False)
    assert _KEY not in seen.model_dump_json()
    assert choice.ask(admin.town.app, QUESTION) == "ok"
    assert _heard(thinker) == ("gemini", "gemini-3.1-flash-lite", _KEY)


def test_a_model_without_a_name_stays_off(town: Town) -> None:
    """One provider has no suggestion, so its name has to be given."""
    off = _deploy(town, Thinker(), llm_default_provider="openai")
    with pytest.raises(ModelError, match="^off$"):
        choice.ask(off.app, QUESTION)
    on = _deploy(town, Thinker(reply="ok"), llm_default_provider="openai", llm_default_model="m")
    assert choice.ask(on.app, QUESTION) == "ok"


def test_the_limit_of_the_deployment_counts(town: Town) -> None:
    """The second question of the day does not go out."""
    app = _deploy(town, Thinker(), llm_default_daily_budget=1).app
    choice.ask(app, QUESTION)
    with pytest.raises(ModelError, match="^budget$"):
        choice.ask(app, QUESTION)


def test_the_model_of_the_deployment_can_be_tried(town: Town) -> None:
    """Its result stays until the deployment names another model."""
    admin = keeper(_deploy(town, Thinker()))
    admin.person.call("POST", "/admin/model/test", None, 202)
    assert chosen(admin).test_state == "waiting"
    admin.town.work()
    seen = chosen(admin)
    assert (seen.test_state, seen.tested_at) == ("works", town.world.now)
    other = _deploy(town, Thinker(), llm_default_model="other").app
    with other.sessions() as db:
        row = choice.current(other, db)
        assert row is not None
        assert (row.model, row.test_state, row.tested_at) == ("other", "none", None)


def test_an_app_admin_decides_over_the_deployment(town: Town) -> None:
    """The own choice comes first. Without it, the model of the deployment is back."""
    thinker = Thinker(reply="ok")
    admin = keeper(_deploy(town, thinker))
    choose(admin, provider="anthropic", model="claude-x")
    choice.ask(admin.town.app, QUESTION)
    assert _heard(thinker) == ("anthropic", "claude-x", KEY)
    admin.person.call("POST", "/admin/model/forget", admin.proof(), 204)
    assert chosen(admin).model == "gemini-3.1-flash-lite"
    # Only the server can turn this one off.
    refused = admin.person.refused("POST", "/admin/model/forget", admin.proof(), 409)
    assert refused == "model_of_server"


def test_another_model_can_use_the_key_of_the_deployment(town: Town) -> None:
    """It stays on the server, so a new one there counts at once. It never goes to another provider."""
    thinker = Thinker(reply="ok")
    admin = keeper(_deploy(town, thinker))
    seen = _save(admin)
    assert (seen.model, seen.daily_calls, seen.key_set_at) == ("other", 3, None)
    with town.app.sessions() as db:
        assert db.get_one(ModelChoice, choice.USE).sealed_key == b""
    choice.ask(admin.town.app, QUESTION)
    assert _heard(thinker) == ("gemini", "other", _KEY)
    renewed = _deploy(town, thinker, llm_default_api_key=SecretStr("another-key"))
    choice.ask(renewed.app, QUESTION)
    assert _heard(thinker) == ("gemini", "other", "another-key")
    body = admin.proof(provider="anthropic", model="claude-x", daily_calls=3)
    assert admin.person.refused("PUT", "/admin/model", body, 409) == "key_needed"
    # Without the key of the deployment, the page asks for one.
    assert chosen(replace(admin, town=town)).model == "other"
    with pytest.raises(ModelError, match="^key$"):
        choice.ask(town.app, QUESTION)
