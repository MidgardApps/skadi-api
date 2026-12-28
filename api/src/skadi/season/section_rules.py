"""Who decides about a race that belongs to a section."""

from sqlalchemy.orm import Session

from skadi.season.models import TeamRace
from skadi.season.terms import TermsBody
from skadi.teams.access import Access
from skadi.teams.queries import get_section


def check_section(db: Session, access: Access, entry: TeamRace | None, body: TermsBody) -> None:
    """Let an admin of a section decide only about its races, and refuse an unknown section."""
    if entry is not None:
        access.require(entry.section_id)
    if entry is None or "section_id" in body.model_fields_set:
        access.require(body.section_id)
        if body.section_id is not None:
            get_section(db, access.team.id, body.section_id)
