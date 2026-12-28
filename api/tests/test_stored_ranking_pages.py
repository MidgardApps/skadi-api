"""The period, the order, and the pages of the stored ranking come from the database."""

from datetime import date

import pytest
from sqlalchemy import select

from calendar_kit import make_facts
from kit import Town
from ranked_club import Club
from skadi.scoring import routes
from skadi.scoring.models import RaceScore
from skadi.scoring.presets import presets
from skadi.scoring.ranked import Ranked
from skadi.scoring.routes import Ranking

_PERIOD = "?first=2026-01-01&last=2027-09-01"


def _pages(club: Club) -> list[Ranked]:
    """Read the period two races at a time."""
    path = f"{club.team}/ranking{_PERIOD}&limit=2"
    page = club.ana.get(path, Ranking)
    paged = page.items
    while page.next_cursor and len(paged) < 20:
        page = club.ana.get(f"{path}&cursor={page.next_cursor}", Ranking)
        paged += page.items
    return paged


def test_the_pages_join_to_the_whole_list(town: Town) -> None:
    """Also between races with equal scores."""
    club = Club(town)
    for number in range(3):
        town.world.calendar.put(make_facts(f"Igual {number}", date(2027, 9, 1)), town.world.now)
    town.sync()
    whole = club.shown(_PERIOD)
    assert len(whole) == 9
    assert _pages(club) == whole


def test_a_period_leaves_out_the_other_days(town: Town) -> None:
    """Both ends count, and a past race shows only when the period asks for it."""
    club = Club(town)
    assert club.ids["Passada"] in {item.race_id for item in club.shown(_PERIOD)}
    early = {item.race_id for item in club.shown("?last=2027-04-14")}
    assert early == {club.ids["Prova 0"], club.ids["Escolhida"]}


def test_a_preview_scores_a_fixed_number_of_races(
    town: Town, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The next ones, in pages, and nothing is stored."""
    club = Club(town)
    monkeypatch.setattr(routes, "MOST", 3)
    body = presets()[1].model_dump(mode="json")
    path = f"{club.team}/ranking/preview?limit=2"
    first = Ranking.model_validate_json(club.ana.post_json(path, body, 200))
    more = f"{path}&cursor={first.next_cursor}"
    rest = Ranking.model_validate_json(club.ana.post_json(more, body, 200))
    assert (len(first.items), len(rest.items), rest.next_cursor) == (2, 1, None)
    names = ("Prova 0", "Escolhida", "Prova 1")
    assert {item.race_id for item in [*first.items, *rest.items]} == {
        club.ids[name] for name in names
    }
    with town.app.sessions() as db:
        assert db.scalars(select(RaceScore)).all() == []
