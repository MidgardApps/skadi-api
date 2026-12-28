"""Lists with titles that no rule knows."""

from list_kit import Web, clock, read, runner, table, who
from skadi.lists.reader import Reading
from skadi.lists.roles import ColumnRoles

OTHER = "https://xistarca.pt/lista"


def _odd_list(count: int = 20) -> str:
    """Write a list with titles that no rule knows."""
    rows = [[str(n), str(100 + n), runner(n), clock(n)] for n in range(1, count + 1)]
    return table(["#", "Nr", "Corredor/a", "Dorsal"], rows)


def test_an_unknown_list_is_described_without_its_content() -> None:
    """The model gets shapes, and its answer is used for the next page too."""
    web = Web({OTHER: _odd_list()}, roles=ColumnRoles(name=[2], time=3, rank=0, bib=1))
    (found,) = read(web, OTHER, who(runner(3), bib="103")).found
    assert (found.match.certain, found.match.line.rank) == (True, 3)
    (question,) = web.questions
    sent = question.model_dump_json()
    assert question.platform == "xistarca.pt"
    for place in range(1, 21):
        assert not any(word in sent for word in (*runner(place).split(), str(100 + place)))


def test_a_wrong_answer_stores_nothing() -> None:
    """The order of rank and time proves the columns. Otherwise the list counts as unread."""
    page = table(
        ["#", "Quem", "A", "B"],
        [[str(n), runner(n), clock(n), clock(40 - n, 600 * (n % 5))] for n in range(1, 21)],
    )
    web = Web({OTHER: page}, roles=ColumnRoles(name=[1], time=3, rank=0))
    assert read(web, OTHER, who(runner(3))) == Reading([], unread=True)
    silent = Web({OTHER: page})
    assert read(silent, OTHER, who(runner(3))) == Reading([], unread=True)


def test_a_list_with_too_many_columns_is_not_asked_about() -> None:
    """The question has a limit."""
    web = Web({OTHER: table(["#"] * 30, [["x"] * 30])})
    assert read(web, OTHER, who("Rita Lobo")).unread
    assert web.questions == []
