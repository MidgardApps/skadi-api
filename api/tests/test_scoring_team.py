"""Criteria about what the team thinks and did."""

from datetime import timedelta

import pytest

from calendar_kit import make_facts
from criteria import LISBOA, part
from skadi.scoring.criteria import sub_score
from skadi.scoring.rules import Attendance, Interest, Price, Quality
from skadi.scoring.signals import Opinion, Subject


def test_quality() -> None:
    """What is not known does not count."""
    rule = Quality(id="a", label="Q", weight=1)
    facts = make_facts()
    assert part(rule, facts) == 0
    facts.regulamento_url = facts.guia_do_atleta_url = "https://example.org/"
    facts.distances[0].gpx_url = "https://example.org/gpx"
    assert part(rule, facts) == pytest.approx(0.5)
    facts.edition_number = 10
    assert part(rule, facts, Opinion(rating=5)) == pytest.approx(0.8)
    only_ratings = Quality(id="a", label="Q", weight=1, maturity=0, documents=0, logistics=0)
    assert part(only_ratings, facts) is None


def test_interest() -> None:
    """Votes, free dates, and price. The share of the old mark counts for nothing."""
    rule = Interest(id="a", label="I", weight=1, votes=0.4, spacing=0.2, priority=0.9, price=0.2)
    assert rule.priority == 0
    assert part(rule, opinion=Opinion(votes=1.0)) == pytest.approx(
        (0.6 + 0.2 * (1 - 18 / 40)) / 0.8
    )
    alone = Interest(id="a", label="I", weight=1)
    silent, liked, disliked = (part(alone, opinion=Opinion(votes=it)) for it in (None, 0.9, 0.1))
    assert silent == pytest.approx(0.5 / 0.75)
    assert part(alone, opinion=Opinion(votes=0.5)) == silent
    assert (liked or 0) > (silent or 0) > (disliked or 1)
    facts = make_facts()
    facts.enrollment_windows = []
    busy = frozenset({facts.start_date + timedelta(days=6)})
    near = Subject(facts, LISBOA, Opinion(votes=0.5), busy)
    assert sub_score(rule, near, 6) == pytest.approx(0.2 / 0.6)
    assert sub_score(rule, near, 5) == pytest.approx(0.4 / 0.6)


def test_attendance() -> None:
    """Many editions with many athletes. Recent years can count more."""
    rule = Attendance(id="a", label="H", weight=1)
    assert part(rule) == 0
    years = {2022: 8, 2023: 8, 2024: 8, 2025: 8}
    assert part(rule, opinion=Opinion(attendance=years)) == 1
    assert part(rule, opinion=Opinion(attendance={2026: 4})) == pytest.approx(0.125 + 0.25)
    faded = rule.model_copy(update={"recency": 0.5})
    assert part(faded, opinion=Opinion(attendance={2024: 8})) == pytest.approx(0.25 / 8 + 0.5)


def test_price() -> None:
    """Free is best, and an unknown price is unknown."""
    rule = Price(id="a", label="C", weight=1, expensive_eur=36)
    assert part(rule) == 0.5
    facts = make_facts()
    facts.enrollment_windows = []
    assert part(rule, facts) is None
