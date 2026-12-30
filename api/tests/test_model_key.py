"""The key of the model after a change of the secret."""

from dataclasses import replace

import pytest
from pydantic import SecretStr

from admins import keeper
from kit import Town
from skadi.jobs.worker import HANDLERS
from skadi.llm import choice
from skadi.llm.models import ModelChoice
from skadi.llm.transport import ModelError
from thinker import QUESTION, Thinker, choose, with_model


def test_a_change_of_the_audit_secret_keeps_the_key(town: Town) -> None:
    """The hourly job encrypts it again. Without the old secret, the page says so."""
    thinker = Thinker(reply="olá")
    admin = keeper(with_model(town, thinker))
    choose(admin)
    app = admin.town.app
    old, new = app.settings.audit_secret, SecretStr("n" * 32)
    both = replace(
        app,
        settings=app.settings.model_copy(
            update={"audit_secret": new, "audit_secret_previous": old}
        ),
    )
    only = replace(app, settings=app.settings.model_copy(update={"audit_secret": new}))
    with pytest.raises(ModelError, match="^key$"):
        choice.ask(only, QUESTION)
    with app.sessions() as db:
        assert not choice.is_readable(only, db.get_one(ModelChoice, choice.USE))
        HANDLERS["factor_keys"](both, db, {})
    assert choice.ask(only, QUESTION) == "olá"
