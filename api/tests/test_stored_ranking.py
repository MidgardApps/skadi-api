"""The stored ranking is the calculated one, whatever changes."""

from collections.abc import Callable
from datetime import date

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from calendar_kit import make_facts
from custom import custom
from kit import Town
from ranked_club import CHANGES, Club
from skadi.catalog.models import Race
from skadi.deps import Context
from skadi.scoring import routes
from skadi.scoring.models import RaceScore
from skadi.scoring.presets import presets
from skadi.scoring.ranked import Ranked, Scored, rank
from skadi.scoring.routes import Ranking
from skadi.scoring.rules import Scoring
from skadi.teams.models import Team


@pytest.mark.parametrize("name", CHANGES)
def test_every_change_gives_a_new_ranking(town: Town, name: str) -> None:
    """The stored rows equal a calculation from nothing, before and after the change."""
    club = Club(town)
    before = club.shown()
    assert before == club.calculated()
    CHANGES[name](club)
    after = club.shown()
    assert after == club.calculated()
    assert after != before


def _before_each_run(monkeypatch: pytest.MonkeyPatch, step: Callable[[], None]) -> None:
    """Do something between the look at the inputs and the calculation."""

    def run(
        app: Context, db: Session, team: Team, scoring: Scoring, races: list[Race]
    ) -> list[Scored]:
        """Calculate like the original."""
        found = rank(app, db, team, scoring, races)
        step()
        return found

    monkeypatch.setattr("skadi.scoring.stored.rank", run)


def test_nothing_is_scored_twice(town: Town, monkeypatch: pytest.MonkeyPatch) -> None:
    """Only the first read after a change does the work. A new day or release is a change."""
    club, runs = Club(town), list[int]()
    _before_each_run(monkeypatch, lambda: runs.append(1))
    for person in (club.ana, club.rui, club.ana):
        club.shown(person=person)
    assert len(runs) == 1
    town.pass_time(days=1)
    club.shown()
    club.shown()
    assert len(runs) == 2
    monkeypatch.setattr("skadi.scoring.stored.__version__", "9.9.9")
    club.shown()
    assert len(runs) == 3


def test_a_change_during_the_calculation_is_not_lost(
    town: Town, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The scores are old at once, and the next read makes new ones."""
    club = Club(town)

    def slip_in() -> None:
        """Move a race from another connection, as the copy of the calendar does."""
        with town.app.sessions() as db:
            race = db.get_one(Race, club.ids["Prova 0"])
            facts = race.facts
            facts.latitude = 41.0
            race.describe(facts, town.app.now())
            db.commit()

    _before_each_run(monkeypatch, slip_in)
    assert club.shown() != club.calculated()
    assert club.shown() == club.calculated()


def test_a_period_and_its_pages_come_from_the_database(town: Town) -> None:
    """The pages join to the whole list, also between equal scores."""
    club = Club(town)
    for number in range(3):
        town.world.calendar.put(make_facts(f"Igual {number}", date(2027, 9, 1)), town.world.now)
    town.sync()
    period = "?first=2026-01-01&last=2027-09-01"
    whole = club.shown(period)
    assert club.ids["Passada"] in {item.race_id for item in whole}
    assert len(whole) == 9
    paged, cursor = list[Ranked](), ""
    for _ in range(5):
        page = club.ana.get(f"{club.team}/ranking{period}&limit=2{cursor}", Ranking)
        paged += page.items
        cursor = f"&cursor={page.next_cursor}"
    assert page.next_cursor is None
    assert paged == whole
    early = {item.race_id for item in club.shown("?last=2027-04-14")}
    assert early == {club.ids["Prova 0"], club.ids["Escolhida"]}


def test_a_team_keeps_only_its_own_scores(town: Town) -> None:
    """The own race of a team is in no other ranking, and a deleted race leaves no row."""
    club, zoe = Club(town), town.person("Zoe")
    other = town.team(zoe)
    club.ana.call("POST", f"{club.team}/races", custom(), 201)
    others = {item.race_id for item in zoe.get(f"{other}/ranking", Ranking).items}
    (own,) = {item.race_id for item in club.shown()} - others
    club.ana.call("DELETE", f"{club.team}/races/{own}", status=204)
    club.shown()
    with town.app.sessions() as db:
        assert own not in set(db.scalars(select(RaceScore.race_id)))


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
