"""Read the ranking of a team or of a section."""

from people import Person
from skadi.scoring.paged import Ranking
from skadi.scoring.ranked import Ranked


def ranking_of(person: Person, where: str) -> dict[str, Ranked]:
    """Return the ranking of a team or a section by race."""
    items = person.get(f"{where}/ranking", Ranking).items
    return {str(item.race_id): item for item in items}
