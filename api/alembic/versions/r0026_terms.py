"""Drop the two marks of a race in the season, and the preset for road and trail."""

import json
from typing import TypedDict

import sqlalchemy as sa
from alembic import op

revision = "0026"
down_revision = "0025"

_MARKS = ("priority", "quality")
_SETTINGS = (("team_scorings", "team_id"), ("section_scorings", "section_id"))


class _Rule(TypedDict, total=False):
    """The parts of a criterion that change here. The others stay as they are."""

    kind: str
    priority: float


class _Scoring(TypedDict):
    """The parts of the criteria that change here."""

    preset: str
    criteria: list[_Rule]


def _without_marks(document: str) -> str:
    """Return criteria without the share of the priority. The old preset becomes the own numbers.

    The release before this one reads the result too.
    """
    scoring: _Scoring = json.loads(document)
    if scoring["preset"] == "mixed":
        scoring["preset"] = "own"
    for rule in scoring["criteria"]:
        if rule["kind"] == "interest":
            rule["priority"] = 0
    return json.dumps(scoring, ensure_ascii=False, separators=(",", ":"))


def upgrade() -> None:
    """Drop the columns, and take their share out of the stored criteria."""
    op.execute("SET LOCAL lock_timeout = '5s'")
    link = op.get_bind()
    for table, owner in _SETTINGS:
        key, text = sa.column(owner, sa.Uuid()), sa.column("document", sa.Text())
        rows = sa.table(table, key, text)
        for ident, document in link.execute(sa.select(key, text).select_from(rows)).all():
            changed = {"document": _without_marks(document)}
            link.execute(sa.update(rows).where(key == ident).values(changed))
    for name in _MARKS:
        op.drop_column("team_races", name)


def downgrade() -> None:
    """Add the columns again, with 0. The marks themselves are gone."""
    op.execute("SET LOCAL lock_timeout = '5s'")
    for name in _MARKS:
        column = sa.Column(name, sa.Integer(), server_default="0", nullable=False)
        op.add_column("team_races", column)
        op.alter_column("team_races", name, server_default=None)
        op.create_check_constraint(
            op.f(f"ck_team_races_{name}"), "team_races", f"{name} between -2 and 2"
        )
