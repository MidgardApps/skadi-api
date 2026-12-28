"""One line of a list that fits two athletes."""

from uuid import uuid4

from skadi.lists.match import Wanted, match_lines
from test_list_cases import line


def test_one_line_for_two_people_is_a_doubt() -> None:
    """Except when both are the same person in two teams."""
    one, two = uuid4(), uuid4()
    lines = [line("Rita Lobo")]
    twins = [Wanted(uuid4(), person, ("Rita Lobo",), "") for person in (one, two)]
    assert [item.certain for item in match_lines(lines, twins)] == [False, False]
    same = [Wanted(uuid4(), one, ("Rita Lobo",), "") for _ in range(2)]
    assert [item.certain for item in match_lines(lines, same)] == [True, True]
