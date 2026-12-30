"""Try the chosen model with one small question."""

from time import monotonic

from pydantic import BaseModel, ValidationError
from sqlalchemy.orm import Session

from skadi.deps import Context
from skadi.llm.choice import USE, ask
from skadi.llm.models import ModelChoice
from skadi.llm.transport import ModelError, Question
from skadi.llm.wire import read_answer, wire_schema


class _Reply(BaseModel):
    """The smallest answer that shows that a model follows a schema."""

    town: str = ""


def _try(app: Context) -> tuple[str, str]:
    """Ask, and say whether it worked."""
    prompt = "Answer with the town that the text names."
    question = Question(prompt, "A corrida parte de Faro.", wire_schema(_Reply))
    started = monotonic()
    try:
        town = read_answer(ask(app, question), _Reply).town
    except ModelError as error:
        return "failed", str(error)
    except ValidationError:
        return "failed", "unreadable"
    if "faro" not in town.casefold():
        return "failed", "wrong"
    return "works", f"{round((monotonic() - started) * 1000)} ms"


def run(app: Context, db: Session, _payload: dict[str, str]) -> None:
    """Run the test that an app admin asked for, and store how it ended."""
    db.commit()
    state, note = _try(app)
    row = db.get(ModelChoice, USE, with_for_update=True, populate_existing=True)
    if row is not None and row.test_state == "waiting":
        row.test_state, row.test_note, row.tested_at = state, note, app.now()
    db.commit()
