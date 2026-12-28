"""Names, times, and masks, with cases that the web app shares."""

from pathlib import Path
from uuid import uuid4

import pytest
from pydantic import BaseModel, TypeAdapter

from skadi.lists.lines import Line, parse_time
from skadi.lists.mask import MaskedColumn, masked, shape
from skadi.lists.match import Wanted, match_lines
from skadi.lists.names import likeness
from skadi.lists.table import Column, Table


class _Certain(BaseModel):
    """An athlete, a list, and the line that fits."""

    names: list[str]
    bib: str
    lines: list[tuple[str, str]]
    line: int | None
    certain: bool


class _Codes(BaseModel):
    """The cells of a column, and the codes that may leave."""

    cells: list[str]
    codes: list[str]


class _Cases(BaseModel):
    """Everything in the file."""

    likeness: list[tuple[str, str, float]]
    times: list[tuple[str, int | None]]
    shapes: list[tuple[str, str]]
    codes: list[_Codes]
    certain: list[_Certain]


CASES = TypeAdapter(_Cases).validate_json((Path(__file__).parent / "list_cases.json").read_bytes())


def line(name: str, bib: str = "", seconds: int = 3000, rank: int | None = None) -> Line:
    """Build a line of somebody who finished."""
    return Line(name, bib, "finished", seconds, rank, None, None, "")


@pytest.mark.parametrize(("first", "second", "score"), CASES.likeness)
def test_names_are_compared_in_both_directions(first: str, second: str, score: float) -> None:
    """Accents, order, particles, initials, and one wrong letter."""
    assert likeness(first, second) == pytest.approx(score)
    assert likeness(second, first) == pytest.approx(score)


@pytest.mark.parametrize(("text", "seconds"), CASES.times)
def test_times_are_read(text: str, seconds: int | None) -> None:
    """In every form that the lists use."""
    assert parse_time(text) == seconds


def test_two_parts_can_be_hours() -> None:
    """Only the layout can tell 3:45 of a marathon from 3:45 of a kilometre."""
    assert (parse_time("3:45"), parse_time("3:45", hours_first=True)) == (225, 13500)
    assert parse_time("3:45:10", hours_first=True) == 13510


@pytest.mark.parametrize(("text", "form"), CASES.shapes)
def test_a_shape_hides_the_text(text: str, form: str) -> None:
    """The server refuses what is not a shape."""
    assert shape(text) == form
    assert MaskedColumn(shapes=[form]).shapes == [form]


@pytest.mark.parametrize("case", CASES.codes)
def test_only_known_codes_of_two_rows_leave(case: _Codes) -> None:
    """A bib and a club look like an age group. One row alone could be somebody."""
    (column,) = masked(Table([Column("Esc")], [[cell] for cell in case.cells]))
    assert column.codes == case.codes


@pytest.mark.parametrize("case", CASES.certain)
def test_only_a_clear_line_is_certain(case: _Certain) -> None:
    """The bib or the whole name, and nobody else who fits as well."""
    wanted = Wanted(uuid4(), uuid4(), tuple(case.names), case.bib)
    lines = [line(name, bib) for name, bib in case.lines]
    found = match_lines(lines, [wanted])
    assert [(lines.index(item.line), item.certain) for item in found] == (
        [] if case.line is None else [(case.line, case.certain)]
    )


def test_one_line_for_two_people_is_a_doubt() -> None:
    """Except when both are the same person in two teams."""
    one, two = uuid4(), uuid4()
    lines = [line("Rita Lobo")]
    twins = [Wanted(uuid4(), person, ("Rita Lobo",), "") for person in (one, two)]
    assert [item.certain for item in match_lines(lines, twins)] == [False, False]
    same = [Wanted(uuid4(), one, ("Rita Lobo",), "") for _ in range(2)]
    assert [item.certain for item in match_lines(lines, same)] == [True, True]
