"""When an answer about columns is believed, and which lists are the same."""

import pytest

from model_question import masked_list
from skadi.lists.mask import MaskedColumn
from skadi.lists.roles import ColumnRoles
from skadi.llm.columns import digest_of, fits


@pytest.mark.parametrize(
    ("roles", "good"),
    [
        (ColumnRoles(name=[1], time=2), True),
        (ColumnRoles(name=[1], time=2, rank=0), True),
        (ColumnRoles(name=[1], time=2, team=3), True),
        # Column 3 is empty, so it cannot be a place.
        (ColumnRoles(name=[1], time=2, rank=3), False),
        (ColumnRoles(name=[0], time=2), False),
        (ColumnRoles(name=[1], time=0), False),
        (ColumnRoles(name=[1], time=2, chip_time=0), False),
        (ColumnRoles(name=[1], time=2, gender_rank=1), False),
        (ColumnRoles(name=[1], time=2, category_rank=1), False),
        (ColumnRoles(name=[1], time=1), False),
        (ColumnRoles(name=[1], time=4), False),
        (ColumnRoles(name=[-1], time=2), False),
    ],
)
def test_the_shapes_have_to_agree(roles: ColumnRoles, *, good: bool) -> None:
    """A model can be wrong, so its answer is checked with the masked values."""
    columns = [*masked_list().columns, MaskedColumn(header="Clube")]
    assert fits(roles, columns) is good


def test_half_of_the_values_is_enough() -> None:
    """Who did not finish has no time."""
    names = MaskedColumn(shapes=["Aaaa"])
    roles = ColumnRoles(name=[0], time=1)
    assert fits(roles, [names, MaskedColumn(shapes=["99:99:99", "AAA", " "])])
    assert not fits(roles, [names, MaskedColumn(shapes=["99:99:99", "AAA", "AA"])])


def test_a_list_is_known_by_its_titles_and_kinds() -> None:
    """Another order of the columns, or another kind of value, is another list."""
    base = digest_of(masked_list())
    assert digest_of(masked_list(("#", " QUEM ", "t"))) == base
    others = [masked_list(("#", "Quem", "Tempo")), masked_list()]
    others[1].columns.reverse()
    changed = masked_list()
    changed.columns[0].shapes = ["Aaaa"]
    site = masked_list().model_copy(update={"platform": "example.org"})
    empty = masked_list()
    empty.columns[0].shapes = []
    found = {digest_of(one) for one in (*others, changed, site, empty)}
    assert len(found) == 5
    assert base not in found
