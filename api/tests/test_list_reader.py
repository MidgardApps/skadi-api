"""Read the lists of each site."""

from list_kit import Web, read, record_index, record_list, runner, trail_list, who
from skadi.lists.reader import Reading

RECORD = "https://recordepessoal.pt/resultados"
TRAIL = "https://trilhoperdido.com/classificacoes/trail"
TRAILS = {"Trail": 40.0, "Trail Curto": 12.0, "Trail Longo": 25.0}
OTHER = "https://xistarca.pt/lista"


def test_recordepessoal_over_two_pages() -> None:
    """The index has every race of the site, and a list has 100 rows on each page."""
    web = Web(
        {
            f"{RECORD}?e=9": record_index(9, [(5, "Geral 10km"), (6, "Equipas 10km")]),
            f"{RECORD}?class=5": record_list(1, 60, pages=2),
            f"{RECORD}?class=5&pagina=2": record_list(61, 30, pages=2),
        }
    )
    (found,) = read(web, f"{RECORD}?e=9", who(runner(70))).found
    line = found.match.line
    assert (found.match.certain, line.rank, line.category_rank, line.category) == (
        True,
        70,
        70,
        "M40",
    )
    assert (line.seconds, found.kilometres, found.finishers) == (2890, 10.0, 90)
    assert (len(web.read_pages), web.questions) == (3, [])


def test_reading_stops_when_everybody_is_found() -> None:
    """A long list is not read to its end for nothing. Then nobody knows how many finished."""
    web = Web({f"{RECORD}?class=5": record_list(1, 60, pages=9)})
    (found,) = read(web, f"{RECORD}?class=5", who(runner(7))).found
    assert (found.match.certain, found.finishers) == (True, None)
    assert len(web.read_pages) == 1


def test_a_race_without_results_yet() -> None:
    """Nothing is wrong, so nobody is told."""
    web = Web({f"{RECORD}?e=9": record_index(8, [(5, "Geral")]), OTHER: "<p>Em breve</p>"})
    assert read(web, f"{RECORD}?e=9", who("Rita Lobo")) == Reading()
    assert read(web, OTHER, who("Rita Lobo")) == Reading()


def test_trilhoperdido_reads_only_the_right_distance() -> None:
    """Somebody who runs 25 km is not looked for among those who run 12 km."""
    web = Web({TRAIL: trail_list(5), f"{TRAIL}?prv=Trail+Longo": trail_list(30)})
    (found,) = read(web, TRAIL, who(runner(20), kilometres=24.0), km=TRAILS).found
    assert (found.match.line.rank, found.match.line.seconds) == (20, 2540)
    assert web.read_pages == [TRAIL, f"{TRAIL}?prv=Trail+Longo"]
