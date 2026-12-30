"""Find the results of the athletes of a race some days after it, and tell them."""

from dataclasses import replace
from datetime import timedelta
from functools import partial
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from skadi.catalog.facts import Facts
from skadi.catalog.models import Race
from skadi.deps import Context
from skadi.jobs.queue import enqueue
from skadi.lists.keep import keep, tell_leads
from skadi.lists.match import Wanted
from skadi.lists.reader import RaceReader
from skadi.lists.source import ListSource
from skadi.lists.visits import Found, Reading
from skadi.lists.wanted import find_wanted
from skadi.llm.layouts import answer
from skadi.logging import log
from skadi.season.models import TeamRace

# Days after the race. A site often publishes late, and corrects the list later.
_STEPS = (1, 2, 4, 7, 14)
# A server that was off for some days still asks for the last step.
_LATEST = timedelta(days=21)


def plan(app: Context, db: Session, _payload: dict[str, str]) -> None:
    """Queue the races whose results may be out. Each step after the race runs once."""
    today = app.now().date()
    races = db.scalars(
        select(Race)
        .where(Race.start_date >= today - _LATEST, Race.start_date < today)
        .where(Race.id.in_(select(TeamRace.race_id).where(TeamRace.stage != "dropped")))
    )
    for race in races:
        age = (today - race.start_date).days
        step = max(step for step in _STEPS if step <= age)
        if _addresses(race.facts):
            enqueue(db, app.now(), "results", {"race": str(race.id)}, f"results:{race.id}:{step}")


def fetch(app: Context, db: Session, payload: dict[str, str]) -> None:
    """Read the lists of a race, and keep the rows of the athletes who asked for it."""
    race = db.get(Race, UUID(payload["race"]))
    wanted = find_wanted(db, race) if race else []
    if race is None or not wanted:
        return
    facts, race_id = race.facts, race.id
    # The sites can take minutes. No transaction stays open meanwhile.
    db.commit()
    reading = _read(app, facts, wanted)
    teams = sorted({item.team_id for item in wanted})
    if reading.unread:
        tell_leads(app, db, race_id, _still_waiting(wanted, reading.found))
    for team_id in teams:
        keep(app, db, race_id, team_id, facts, reading.found)
    if reading.failed is not None:
        # What was found is stored. The queue runs the job again for the rest.
        raise reading.failed


def _still_waiting(wanted: list[Wanted], found: list[Found]) -> list[UUID]:
    """List the teams with an athlete who is in no list that was read."""
    seen = {(item.match.wanted.team_id, item.match.wanted.user_id) for item in found}
    return sorted({item.team_id for item in wanted if (item.team_id, item.user_id) not in seen})


def _read(app: Context, facts: Facts, wanted: list[Wanted]) -> Reading:
    """Read every page of a race, and keep one line for each athlete."""
    reader = RaceReader(source_of(app), wanted, facts.active_distances())
    for address, length in _addresses(facts):
        reader.read(address, length)
    found = _best(reader.reading.found)
    log("results read", count=len(found), kind="unread" if reader.reading.unread else "read")
    return replace(reader.reading, found=found)


def source_of(app: Context) -> ListSource:
    """Return the ways to the lists, with the chosen model for the columns that no rule knows."""
    if app.lists.ask is not None:
        return app.lists
    return replace(app.lists, ask=partial(answer, app))


def _addresses(facts: Facts) -> list[tuple[str, float | None]]:
    """List the pages of a race, each with the length of its distance when it has only one.

    Also those on a site that nobody may read, so that the leads hear about them.
    """
    found: dict[str, float | None] = {}
    for distance in facts.active_distances():
        if distance.results_url and distance.results_url != facts.results_url:
            found[distance.results_url] = distance.distance_km
    if facts.results_url:
        found[facts.results_url] = None
    return list(found.items())


def _best(found: list[Found]) -> list[Found]:
    """Keep one line for each athlete of a team: the first certain one, or else the first."""
    best: dict[tuple[UUID, UUID], Found] = {}
    for item in found:
        key = (item.match.wanted.team_id, item.match.wanted.user_id)
        if key not in best or (item.match.certain and not best[key].match.certain):
            best[key] = item
    return list(best.values())
