"""The whole time and the moving time of a run, and runs that an older app measured wrong."""

import pytest

from kit import Town
from league import boards, bring, league, runs, training


def test_a_run_shows_both_times(town: Town) -> None:
    """A training counts with its moving time, as before."""
    team, (ana,) = league(town, "Ana")
    body = training(km=10, surface="trail", seconds=4000, moving_seconds=3600, descent_m=90)
    run = bring(ana, team, body)
    assert (run.seconds, run.moving_seconds, run.descent_m) == (4000, 3600, 90)
    ((_, _, pace),) = boards(ana, team)["trail_short"]
    assert pace == pytest.approx(3600 / 11, abs=0.1)


@pytest.mark.parametrize(
    ("field", "value"), [("moving_seconds", 3700), ("moving_seconds", 1200), ("descent_m", 9000)]
)
def test_impossible_values_are_refused(town: Town, field: str, value: int) -> None:
    """Moving longer than the run, faster than the world record, or down a wall."""
    team, (ana,) = league(town, "Ana")
    body = {**training(km=12), field: value}
    assert ana.refused("POST", f"{team}/league/runs", body, 422) == "implausible"


def test_the_same_run_again_corrects_an_old_one(town: Town) -> None:
    """Only one that an older app sent. The next time it is the same run."""
    team, (ana, rui) = league(town, "Ana", "Rui")
    old = bring(ana, team, training(km=8.03, seconds=2658))
    bring(rui, team, training(km=8.03, seconds=2658))
    other = bring(ana, team, training(km=8.6, seconds=2700))
    fixed = training(km=8.01, seconds=3083, moving_seconds=2983)
    assert bring(ana, team, fixed).id == old.id
    found = {run.id: (run.seconds, run.moving_seconds) for run in runs(ana, team)}
    assert found == {old.id: (3083, 2983), other.id: (2700, None)}
    assert ana.refused("POST", f"{team}/league/runs", fixed, 409) == "run_exists"
    assert [run.seconds for run in runs(rui, team)] == [2658]


def test_another_run_of_the_day_stays(town: Town) -> None:
    """An older app replaces nothing, and neither does a run that is longer or was faster."""
    team, (ana,) = league(town, "Ana")
    bring(ana, team, training(km=8, seconds=2700))
    for body in (
        training(km=8, seconds=2900),
        training(km=8, seconds=2600, moving_seconds=2500),
        training(km=8.3, seconds=2900, moving_seconds=2800),
    ):
        bring(ana, team, body)
    assert len(runs(ana, team)) == 4
