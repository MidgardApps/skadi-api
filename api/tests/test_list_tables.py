"""Read tables that are broken or have no titles."""

from list_kit import runner
from skadi.lists.roles import table_of


def test_a_broken_page_still_gives_its_rows() -> None:
    """Cells that nobody closed, a script in a cell, and a table inside another."""
    page = (
        "<table><tr><th>Nome<th>Tempo</tr><tr><td>Rita Lobo<script>x</script></td>"
        "<td>48:10<table><tr><td>y</td></tr></table></td></tr><tr><td>so uma</td></tr></table></p>"
    )
    found = table_of(page)
    assert found is not None
    assert [column.title for column in found.columns] == ["Nome", "Tempo"]
    assert found.rows[0][0] == "Rita Lobo"


def test_a_list_without_titles_has_none() -> None:
    """The first runner is not taken for a title, which would leave the service."""
    found = table_of(f"<table><tr><th>{runner(1)}</th><td>48:10</td></tr></table>")
    assert found is not None
    assert [column.title for column in found.columns] == ["", ""]
    assert table_of("<p>nada</p>") is None


def test_a_runner_is_not_a_title() -> None:
    """A club with the name of a title does not turn the first runner into the titles."""
    row = f"<tr><td>{runner(1)}</td><td>Geral</td><td>48:10</td></tr>"
    found = table_of(f"<table>{row}{row}</table>")
    assert found is not None
    assert [column.title for column in found.columns] == ["", "", ""]
    assert len(found.rows) == 2
