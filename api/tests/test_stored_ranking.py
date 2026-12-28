"""The stored ranking is the calculated one, whatever changes."""

from collections.abc import Callable

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from custom import custom
from kit import Town
from ranked_club import CHANGES, Club
from skadi.catalog.models import Race
from skadi.deps import Context
from skadi.scoring.models import RaceScore
from skadi.scoring.ranked import Scored, rank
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
