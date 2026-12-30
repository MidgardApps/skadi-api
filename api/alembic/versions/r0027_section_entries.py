"""Let each section of a team have its own entry for the same race."""

import sqlalchemy as sa
from alembic import op

revision = "0027"
down_revision = "0026"

_OLD = "uq_team_races_team_id_race_id"
_NEW = "uq_team_races_team_id_race_id_section_id"


def _twice() -> sa.Select[int]:
    """Count the races of a team with more than one entry."""
    keys = sa.column("team_id", sa.Uuid()), sa.column("race_id", sa.Uuid())
    entries = sa.table("team_races", *keys)
    found = sa.select(*keys).select_from(entries).group_by(*keys).having(sa.func.count() > 1)
    return sa.select(sa.func.count()).select_from(found.subquery())


def upgrade() -> None:
    """Count the section in the key. Two entries without a section are still the same one."""
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.drop_constraint(op.f(_OLD), "team_races", type_="unique")
    op.create_unique_constraint(
        op.f(_NEW),
        "team_races",
        ["team_id", "race_id", "section_id"],
        postgresql_nulls_not_distinct=True,
    )


def downgrade() -> None:
    """Return to one entry for each race. A race with two entries has to be settled by people."""
    op.execute("SET LOCAL lock_timeout = '5s'")
    twice = op.get_bind().execute(_twice()).scalar_one()
    if twice:
        raise RuntimeError(f"{twice} races have an entry for more than one section")
    op.drop_constraint(op.f(_NEW), "team_races", type_="unique")
    op.create_unique_constraint(op.f(_OLD), "team_races", ["team_id", "race_id"])
