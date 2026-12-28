"""What leaves the service about a list."""

import pytest
from pydantic import ValidationError

from skadi.lists.mask import MaskedColumn, masked
from skadi.lists.table import Column, Table


def test_nothing_readable_leaves() -> None:
    """Names, clubs, bibs, and a number in a title are hidden. Short codes stay."""
    table = Table(
        [Column("Nome"), Column("Dorsal 12345"), Column("Esc", "escalao")],
        [
            ["Rita Lobo", "4471", "F40"],
            ["Bruno Melo", "4472", "M45 Clube do Bairro"],
            ["Eva Pinto", "4473", "F40 M45"],
        ],
    )
    name, bib, group = masked(table)
    assert (name.header, name.shapes, name.codes) == (
        "Nome",
        ["Aaaa Aaaa", "Aaaaa Aaaa", "Aaa Aaaaa"],
        [],
    )
    assert (bib.header, bib.shapes) == ("", ["9999"])
    assert (group.hint, group.codes) == ("escalao", ["F40", "M45"])
    assert "A99 Aaaaa aa Aaaaaa" in group.shapes


@pytest.mark.parametrize("bad", [{"shapes": ["Rita"]}, {"codes": ["RITA"]}, {"codes": ["1234"]}])
def test_the_api_refuses_a_readable_value(bad: dict[str, list[str]]) -> None:
    """Also from a browser with an old version."""
    with pytest.raises(ValidationError):
        MaskedColumn.model_validate(bad)


def test_the_api_drops_a_code_that_is_not_in_the_list() -> None:
    """A browser with an old version may still send a bib or a club."""
    column = MaskedColumn.model_validate({"codes": ["M40", "F12", "ACB21", "DNF", "SLB"]})
    assert column.codes == ["M40", "DNF"]
