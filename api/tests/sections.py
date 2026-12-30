"""Steps that the tests of the sections share."""

from pydantic import TypeAdapter

from kit import Town
from people import Json, Person
from skadi.teams.section_routes import SectionMemberView, SectionView

_SECTIONS = TypeAdapter(list[SectionView])
_PEOPLE = TypeAdapter(list[SectionMemberView])


def add(admin: Person, team: str, name: str, kind: str = "trail") -> str:
    """Add a section and return its path."""
    made = admin.send("POST", f"{team}/sections", {"name": name, "kind": kind}, SectionView, 201)
    return f"{team}/sections/{made.id}"


def put(caller: Person, section: str, person: Person, role: str = "athlete") -> None:
    """Bring somebody into a section."""
    caller.call("PUT", f"{section}/members/{person.id}", {"role": role}, 204)


def seen(person: Person, team: str) -> dict[str, tuple[int, str | None]]:
    """Return the size of each section and the place of the caller in it."""
    rows = _SECTIONS.validate_json(person.call("GET", f"{team}/sections").content)
    return {row.name: (row.members, row.role) for row in rows}


def inside(person: Person, section: str) -> dict[str, str]:
    """Return the role of everybody in a section."""
    rows = _PEOPLE.validate_json(person.call("GET", f"{section}/members").content)
    return {row.alias: row.role for row in rows}


def ident(section: str) -> str:
    """Return the id at the end of a path."""
    return section.rpartition("/")[2]


def club(town: Town) -> tuple[Person, Person, Person, str, str]:
    """Return the owner, the admin of the trail section, an athlete of it, the team, the section."""
    ana, rui, eva = (town.person(name) for name in ("Ana", "Rui", "Eva"))
    team = town.team(ana, rui, eva)
    trail = add(ana, team, "Trail")
    put(ana, trail, rui, "admin")
    put(rui, trail, eva)
    return ana, rui, eva, team, trail


def of_section(section: str | None, **terms: str) -> Json:
    """Return the terms of a race for a section, or for the whole team."""
    return {**terms, "section_id": ident(section) if section else None}


def into(section: str, email: str, **more: str) -> Json:
    """Return an invitation into a section."""
    return {"email": email, "section_id": ident(section), **more}
