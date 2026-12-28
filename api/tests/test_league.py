"""Joining the league, bringing runs, and taking them back."""

from kit import Town
from league import JOIN, boards, bring, league, runs, training
from people import Json
from skadi.league.models import Run
from skadi.league.routes import LeagueView


def test_nobody_takes_part_without_asking(town: Town) -> None:
    """The text comes first, and a run needs the answer."""
    ana = town.person("Ana")
    team = town.team(ana)
    before = ana.get(f"{team}/league", LeagueView)
    assert not before.joined and "não sai de lá" in before.consent.text
    assert ana.refused("POST", f"{team}/league/runs", training(), 409) == "not_in_league"
    old: Json = {"consent_version": 0}
    assert ana.refused("PUT", f"{team}/league/me", old, 409) == "consent_changed"
    ana.call("PUT", f"{team}/league/me", JOIN, 204)
    ana.call("PUT", f"{team}/league/me", JOIN, 204)
    assert ana.get(f"{team}/league", LeagueView).joined
    assert boards(ana, team) == {}


def test_leaving_deletes_the_runs(town: Town) -> None:
    """Joining again starts from nothing, and leaving the team does the same."""
    team, (ana, rui) = league(town, "Ana", "Rui")
    bring(rui, team, training())
    rui.call("DELETE", f"{team}/league/me", status=204)
    rui.call("DELETE", f"{team}/league/me", status=204)
    assert boards(ana, team) == {}
    rui.call("PUT", f"{team}/league/me", JOIN, 204)
    bring(rui, team, training())
    ana.call("DELETE", f"{team}/members/{rui.id}", status=204)
    assert boards(ana, team) == {}
    with town.app.sessions() as db:
        assert db.query(Run).count() == 0


def test_a_training_counts_once_and_can_go(town: Town) -> None:
    """The same file twice is refused, and only the athlete deletes a run."""
    team, (ana, rui) = league(town, "Ana", "Rui")
    run = bring(rui, team, training())
    assert run.race_id is None and run.surface == "road"
    assert rui.refused("POST", f"{team}/league/runs", training(), 409) == "run_exists"
    bring(rui, team, training("2026-12-31"))
    assert [row.id for row in runs(rui, team)] == [run.id]
    path = f"{team}/league/runs/{run.id}"
    assert ana.refused("DELETE", path) == "not_yours"
    rui.call("DELETE", path, status=204)
    assert rui.refused("DELETE", path, status=404) == "not_found"
    assert runs(rui, team) == []
