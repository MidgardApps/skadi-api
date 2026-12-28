"""Result pages with made-up people, in the form that each site uses."""

from collections.abc import Callable
from dataclasses import dataclass, field
from uuid import uuid4

from calendar_kit import make_distance
from skadi.lists.layout import LayoutQuestion
from skadi.lists.match import Wanted
from skadi.lists.pages import PageRefused
from skadi.lists.reader import RaceReader
from skadi.lists.roles import ColumnRoles
from skadi.lists.source import ListSource
from skadi.lists.visits import Reading

FIRST = ("Rita", "Bruno", "Célia", "Duarte", "Eva", "Fábio", "Gil", "Helena", "Ivo", "Joana")
LAST = ("Lobo", "Melo", "Neves", "Osório", "Pinto", "Quental", "Rocha", "Sá", "Torres", "Vale")


def runner(place: int) -> str:
    """Return a made-up name, another one for each place up to 100."""
    return f"{FIRST[place % 10]} {LAST[place // 10 % 10]}"


def clock(place: int, start: int = 2400) -> str:
    """Return a time that grows with the place."""
    seconds = start + 7 * place
    return f"{seconds // 3600:02}:{seconds // 60 % 60:02}:{seconds % 60:02}"


def table(titles: list[str], rows: list[list[str]], marks: str = "") -> str:
    """Write a table."""
    head = "".join(f"<th>{title}</th>" for title in titles)
    body = "".join("<tr>" + "".join(f"<td>{cell}</td>" for cell in row) + "</tr>" for row in rows)
    return f"<body><table><tr>{head}</tr>{body}</table>{marks}</body>"


def record_index(event: int, lists: list[tuple[int, str]]) -> str:
    """Write the page of recordepessoal.pt, which lists every race of the site."""
    links = "".join(f'<div><a href="/resultados?class={n}">{name}</a></div>' for n, name in lists)
    other = '<div class="panel" id="panel1"><a href="/resultados?class=1">Geral 10km</a></div>'
    return f'<div id="accordion">{other}<div class="panel" id="panel{event}">{links}</div></div>'


def record_list(first: int, count: int, pages: int = 1) -> str:
    """Write a list of recordepessoal.pt, with the age group and the club beside the name."""
    rows = [
        [
            f'<div class="dorsal">{place}</div>',
            f'<div class="nome"><span>{runner(place)}</span> <span class=" escalao">{place}-M40'
            f'</span></div><div class="d-small">Clube {place % 3}</div>',
            f"Clube {place % 3}",
            clock(place),
        ]
        for place in range(first, first + count)
    ]
    marks = "".join(f'<div data-pagina="{number}">{number}</div>' for number in range(1, pages + 1))
    return table(["Pos", "Atleta", "Equipa", "Tempo"], rows, marks)


def trail_list(count: int) -> str:
    """Write a list of trilhoperdido.com, with a choice of distances."""
    choice = (
        '<select name="prv"><option value="">Corrida (todas)</option>'
        '<option value="Trail Curto">Trail da Serra - Trail Curto</option>'
        '<option value="Trail Longo">Trail da Serra - Trail Longo</option></select>'
    )
    rows = [[str(n), runner(n), str(n), f"{clock(n)}.120", "5:10", ""] for n in range(1, count + 1)]
    return table(["Class Geral", "Nome", "Class Escalão", "Tempo", "Média", ""], rows, choice)


@dataclass
class Web:
    """The sites, and the model of the calendar."""

    pages: dict[str, str] = field(default_factory=dict)
    read_pages: list[str] = field(default_factory=list)
    questions: list[LayoutQuestion] = field(default_factory=list)
    roles: ColumnRoles | None = None
    before_reply: Callable[[], None] = lambda: None

    def read(self, address: str) -> str:
        """Return a page."""
        self.before_reply()
        self.read_pages.append(address)
        if address not in self.pages:
            raise PageRefused("404")
        return self.pages[address]

    def ask(self, question: LayoutQuestion) -> ColumnRoles | None:
        """Answer like the calendar."""
        self.questions.append(question)
        return self.roles


def who(name: str, bib: str = "", kilometres: float | None = None) -> Wanted:
    """Return an athlete."""
    return Wanted(uuid4(), uuid4(), (name,), bib, None, kilometres)


def read(web: Web, address: str, *wanted: Wanted, km: dict[str, float] | None = None) -> Reading:
    """Read an address."""
    reader = RaceReader(
        ListSource(web.read, web.ask),
        list(wanted),
        [make_distance(length, name) for name, length in (km or {}).items()],
    )
    reader.read(address)
    return reader.reading
