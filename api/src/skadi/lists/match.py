"""Find athletes in a list."""

from dataclasses import dataclass
from uuid import UUID

from skadi.lists.lines import Line
from skadi.lists.names import likeness

_POSSIBLE = 0.75
_FITS_A_LITTLE = 0.4
# A title says 10 km, and the calendar 9.8.
_NEAR = 0.15


@dataclass(frozen=True)
class Wanted:
    """An athlete who gave names to look for."""

    team_id: UUID
    user_id: UUID
    names: tuple[str, ...]
    bib: str
    distance_id: UUID | None = None
    kilometres: float | None = None


@dataclass(frozen=True)
class Match:
    """An athlete with a line of the list."""

    wanted: Wanted
    line: Line
    # The bib or the whole name says so. Otherwise the athlete has to look.
    certain: bool


def _score(wanted: Wanted, line: Line) -> float:
    """Say how well a line fits an athlete."""
    name = max(likeness(item, line.name) for item in wanted.names)
    # Somebody else can run with the number, so a bib needs a name that fits a little.
    same_bib = bool(wanted.bib) and wanted.bib == line.bib
    return 2.0 if same_bib and name >= _FITS_A_LITTLE else name


def _best(wanted: Wanted, lines: list[Line]) -> Match | None:
    """Return the best line of an athlete, when one is possible."""
    scores = [_score(wanted, line) for line in lines]
    best = max(scores, default=0.0)
    if best < _POSSIBLE:
        return None
    # Two people with the same name leave a doubt.
    return Match(wanted, lines[scores.index(best)], best >= 1 and scores.count(best) == 1)


def match_lines(lines: list[Line], wanted: list[Wanted]) -> list[Match]:
    """Return the best line for each athlete who has one."""
    found = [match for athlete in wanted if (match := _best(athlete, lines))]
    # One line for two people is a doubt for both. The same person can be in two teams.
    return [
        Match(
            match.wanted,
            match.line,
            match.certain
            and all(
                other.line is not match.line or other.wanted.user_id == match.wanted.user_id
                for other in found
            ),
        )
        for match in found
    ]


def near(first: float, second: float) -> bool:
    """Tell whether two lengths are of the same distance."""
    return abs(first - second) <= _NEAR * max(first, second)
