"""A language model that answers what a test tells it."""

from collections.abc import Callable
from dataclasses import dataclass, field, replace

from admins import Keeper
from kit import Town
from skadi.app import create_app
from skadi.llm.routes import ModelView
from skadi.llm.transport import ModelError, Profile, Question

KEY = "made-up-key-of-a-model"
QUESTION = Question("p", "t", {})


@dataclass
class Thinker:
    """The model, and what it heard."""

    reply: str = '{"town": "Faro"}'
    fails: str = ""
    heard: list[Question] = field(default_factory=list)
    profiles: list[Profile] = field(default_factory=list)
    meanwhile: Callable[[], None] = lambda: None

    def ask(self, question: Question, profile: Profile) -> str:
        """Answer, or fail like a provider."""
        self.heard.append(question)
        self.profiles.append(profile)
        self.meanwhile()
        if self.fails:
            raise ModelError(self.fails)
        return self.reply


def with_model(town: Town, thinker: Thinker) -> Town:
    """Return the same town with a way to a model."""
    app = replace(town.app, ask_model=thinker.ask)
    return Town(create_app(app.settings, app), app, town.world)


def choose(admin: Keeper, **change: str | int) -> ModelView:
    """Choose a model."""
    body = admin.proof(
        **{"provider": "gemini", "model": "gemini-x", "daily_calls": 2, "api_key": KEY, **change}
    )
    return admin.person.send("PUT", "/admin/model", body, ModelView)


def chosen(admin: Keeper) -> ModelView:
    """Read the choice."""
    return admin.person.get("/admin/model", ModelView)
