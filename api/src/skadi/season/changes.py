"""Which entry of a race a change is about, and whether a race can have one more."""

from uuid import UUID

from skadi.errors import ApiError
from skadi.season.choice import asked
from skadi.season.models import TeamRace
from skadi.season.terms import TermsBody
from skadi.teams.access import Access


def unclear() -> ApiError:
    """Build the reply for a change that could mean the entry of more than one section."""
    title = "Várias secções têm esta prova. Atualiza a página e escolhe a secção."
    return ApiError(409, "choose_entry", title)


def changed_entry(rows: list[TeamRace], access: Access, entry_id: UUID | None) -> TeamRace:
    """Return the only entry that a change can mean."""
    found = asked(rows, entry_id)
    led = [row for row in found if access.manages(row.section_id)]
    if not led:
        raise access.refusal()
    if len(led) > 1:
        raise unclear()
    return led[0]


def check_place(rows: list[TeamRace], entry: TeamRace | None, section_id: UUID | None) -> None:
    """Refuse a second entry of a section, or one of the whole team next to one of a section."""
    taken = {row.section_id for row in rows if row is not entry}
    if section_id in taken:
        raise ApiError(409, "already_there", "Esta prova já está na época.")
    # An entry of the whole team is open to the members of every section, so it stands alone.
    if None in taken:
        title = "Esta prova já é de toda a equipa."
        raise ApiError(409, "for_whole_team", title)
    if taken and section_id is None:
        title = "Há secções com esta prova. Tira-a primeiro das secções."
        raise ApiError(409, "for_sections", title)


def meant_entry(
    rows: list[TeamRace], access: Access, entry_id: UUID | None, body: TermsBody
) -> TeamRace | None:
    """Return the entry that new terms are for, or nothing for a race outside of the season."""
    if entry_id is None and not rows:
        return None
    if entry_id is None and "section_id" in body.model_fields_set:
        rows = _same_section(rows, body.section_id)
    return changed_entry(rows, access, entry_id)


def _same_section(rows: list[TeamRace], section_id: UUID | None) -> list[TeamRace]:
    """Find the entry that a client without entries has read. It sends its section back."""
    return [row for row in rows if row.section_id == section_id] or rows
