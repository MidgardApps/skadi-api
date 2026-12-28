"""The page that an athlete shows with the own result."""

import pytest

from kit import Town
from season import race_of_two
from test_results import RUN, _results

PAGE = "https://www.strava.com/activities/123?x=1"


def test_an_athlete_shows_a_page_with_the_result(town: Town) -> None:
    """The team sees it. A list that an admin imports later leaves it alone."""
    ana, rui, _, path = race_of_two(town)
    town.pass_time(days=4)
    rui.call("PUT", f"{path}/results/me", {**RUN, "link": PAGE})
    assert [row.link for row in _results(ana, path)] == [PAGE]
    rows = [{**RUN, "user_id": str(rui.id), "confirmed": True}]
    ana.post_json(f"{path}/results", {"rows": rows}, 204)
    assert [row.link for row in _results(ana, path)] == [PAGE]
    forged = [{**rows[0], "link": PAGE}]
    assert b"invalid_request" in ana.post_json(f"{path}/results", {"rows": forged}, 422)
    rui.call("PUT", f"{path}/results/me", RUN)
    assert [row.link for row in _results(ana, path)] == [None]


@pytest.mark.parametrize(
    "bad",
    [
        "http://example.org/x",
        "javascript:alert(1)",
        "https://ana@example.org/x",
        "https://localhost/x",
        "https://10.0.0.1/x",
        "https://example.org/a b",
        "https://example.org/<b>",
        "https://example.org/\n",
        "https://example.org\\@evil.example",
        "https://example.org/" + "x" * 500,
    ],
)
def test_only_a_plain_https_page_is_stored(town: Town, bad: str) -> None:
    """The browser of a teammate opens it."""
    _, rui, _, path = race_of_two(town)
    town.pass_time(days=4)
    body = {**RUN, "link": bad}
    assert rui.refused("PUT", f"{path}/results/me", body, 422) == "invalid_request"
