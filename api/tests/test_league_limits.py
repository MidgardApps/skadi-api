"""Which runs the league refuses."""

import pytest

from kit import Town
from league import bring, league, training


@pytest.mark.parametrize(
    "change",
    [
        {"day": "2027-01-11"},
        {"day": "1999-12-31"},
        {"seconds": 1400},
        {"best_1k": 100},
        {"best_5k": 1000, "best_1k": 280},
        {"best_half": 6400},
        {"climb_m": 8000},
    ],
)
def test_a_run_that_nobody_did_is_refused(town: Town, change: dict[str, int | str]) -> None:
    """The future, a car, and numbers that do not agree."""
    team, (ana,) = league(town, "Ana")
    body = {**training(), **change}
    assert ana.refused("POST", f"{team}/league/runs", body, 422) == "implausible"


def test_a_training_has_no_map_and_no_heart_rate(town: Town) -> None:
    """The contract has no place for them."""
    team, (ana,) = league(town, "Ana")
    for extra in ("track", "heart_rate", "started_at"):
        body = {**training(), extra: "x"}
        assert ana.refused("POST", f"{team}/league/runs", body, 422) == "invalid_request"


def test_a_year_has_a_limit(town: Town, monkeypatch: pytest.MonkeyPatch) -> None:
    """A script cannot fill the database."""
    monkeypatch.setattr("skadi.league.keep._MOST_IN_A_YEAR", 1)
    team, (ana,) = league(town, "Ana")
    bring(ana, team, training())
    body = training("2027-01-08")
    assert ana.refused("POST", f"{team}/league/runs", body, 409) == "too_many"
    bring(ana, team, training("2026-12-08"))
