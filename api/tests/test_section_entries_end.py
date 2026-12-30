"""What becomes of two entries when a section goes away, or when two races become one."""

from sqlalchemy import select

from calendar_kit import make_facts
from custom import cards
from kit import Town
from merge_kit import id_of, source_of
from season import rows
from sections import of_section
from skadi.season.models import Enrollment, TeamRace
from skadi.season.views import SeasonRace
from two_sections import Shared, go, owners, second, sections, shared


def test_a_section_without_runners_takes_its_entry_along(town: Town) -> None:
    """The other section keeps its own."""
    club = shared(town)
    go(club.eva, club.race, club.of_road)
    club.ana.call("DELETE", club.trail, None, 204)
    assert owners(club.ana, club.race) == sections(club)[1:]
    assert str(club.ana.get(club.race, SeasonRace).entry_id) == club.of_road


def test_a_section_with_runners_gives_the_race_to_the_whole_team(town: Town) -> None:
    """Nobody loses the enrollment."""
    club = shared(town)
    go(club.eva, club.race, club.of_trail)
    go(club.ze, club.race, club.of_road)
    club.ana.call("DELETE", club.trail, None, 204)
    assert owners(club.ana, club.race) == [None]
    assert set(rows(club.ana, club.race)) == {"Eva", "Zé"}


def _other_race(club: Shared, *entries: str | None) -> str:
    """Put a second race into the season for some sections, and return its path."""
    club.town.world.calendar.put(make_facts("Trail da Serra (outro)"), club.town.world.now)
    club.town.sync()
    (card,) = [row for row in cards(club.ana, club.team) if row.name.endswith("(outro)")]
    path = f"{club.team}/season/{card.id}"
    for section in entries:
        second(club.ana, path, section)
    return path


def _merge(club: Shared, gone: str, kept: str) -> None:
    """Let the calendar say that two races are one."""
    first, last = (source_of(club.town, id_of(path)) for path in (gone, kept))
    club.town.world.calendar.merge(first, last, club.town.world.now)
    club.town.sync()


def test_a_merge_joins_the_entries_of_the_same_section(town: Town) -> None:
    """The entries of two sections stay apart."""
    club = shared(town)
    kept = _other_race(club, club.road)
    go(club.eva, club.race, club.of_road)
    _merge(club, club.race, kept)
    assert set(owners(club.ana, kept)) == set(sections(club))
    assert [row.status for row in rows(club.ze, kept).values()] == ["interested"]


def test_a_merge_with_an_entry_of_the_whole_team_joins_them_all(town: Town) -> None:
    """It shuts nobody out."""
    club = shared(town)
    kept = _other_race(club, None)
    go(club.eva, club.race, club.of_trail)
    _merge(club, club.race, kept)
    assert owners(club.ana, kept) == [None]
    assert set(rows(club.ana, kept)) == {"Eva"}


def test_a_merge_leaves_an_athlete_of_both_sections_one_enrollment(town: Town) -> None:
    """The one that is further on stays."""
    club = shared(town)
    kept = _other_race(club, club.road)
    club.ana.call("DELETE", f"{club.race}?entry_id={club.of_road}", None, 204)
    better = go(club.eva, club.race, club.of_trail)
    club.rui.call("PATCH", f"{club.team}/enrollments/{better.id}", {"status": "approved"})
    go(club.eva, kept, str(club.ana.get(kept, SeasonRace).entry_id))
    _merge(club, club.race, kept)
    with town.app.sessions() as db:
        (row,) = db.scalars(select(Enrollment)).all()
        section_id = db.get_one(TeamRace, row.team_race_id).section_id
    assert (str(section_id), row.status) == (sections(club)[0], "approved")


def test_a_race_can_change_its_section_when_the_place_is_free(town: Town) -> None:
    """The entry keeps its id and its people."""
    club = shared(town)
    club.ze.call("DELETE", club.race, None, 204)
    go(club.eva, club.race, club.of_trail)
    club.ana.call("PUT", club.race, of_section(club.road))
    assert owners(club.ana, club.race) == sections(club)[1:]
    assert set(rows(club.ze, club.race)) == {"Eva"}
