"""What the team wants: votes, free dates, and price."""

from datetime import timedelta

import pytest

from calendar_kit import make_facts
from criteria import LISBOA, part
from skadi.scoring.criteria import sub_score
from skadi.scoring.rules import Interest
from skadi.scoring.signals import Opinion, Subject

SHARES = Interest(id="a", label="I", weight=1, votes=0.4, spacing=0.2, priority=0.9, price=0.2)


def test_the_share_of_the_old_mark_counts_for_nothing() -> None:
    """An old client may still send it."""
    assert SHARES.priority == 0
    price = 1 - 18 / 40
    assert part(SHARES, opinion=Opinion(votes=1.0)) == pytest.approx((0.6 + 0.2 * price) / 0.8)


@pytest.mark.parametrize(("votes", "wish"), [(None, 0.5), (0.5, 0.5), (0.9, 0.9), (0.1, 0.1)])
def test_no_vote_counts_like_a_maybe(votes: float | None, wish: float) -> None:
    """The date is free, so its share is full."""
    alone = Interest(id="a", label="I", weight=1)
    found = part(alone, opinion=Opinion(votes=votes))
    assert found == pytest.approx((0.5 * wish + 0.25) / 0.75)


@pytest.mark.parametrize(("days", "expected"), [(6, 0.2), (5, 0.4)])
def test_another_race_close_by_takes_the_share_of_the_free_date(days: int, expected: float) -> None:
    """The team chooses how many days are close."""
    facts = make_facts()
    facts.enrollment_windows = []
    busy = frozenset({facts.start_date + timedelta(days=6)})
    near = Subject(facts, LISBOA, Opinion(votes=0.5), busy)
    assert sub_score(SHARES, near, days) == pytest.approx(expected / 0.6)
