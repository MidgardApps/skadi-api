"""Drop the two marks of a race in the season, and the preset for road and trail."""

import json

import sqlalchemy as sa
from alembic import op

revision = "0026"
down_revision = "0025"

_MARKS = ("priority", "quality")
_SETTINGS = (("team_scorings", "team_id"), ("section_scorings", "section_id"))


def _without_marks(document: str) -> str:
    """Return criteria without the share of the priority. The old preset becomes the own numbers.

    The release before this one reads the result too.
    """
    scoring = json.loads(document)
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
        rows = sa.table(table, sa.column(owner), sa.column("document"))
        for ident, document in link.execute(sa.select(rows.c[owner], rows.c.document)).all():
            changed = {"document": _without_marks(document)}
            link.execute(sa.update(rows).where(rows.c[owner] == ident).values(changed))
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
