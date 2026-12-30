"""Collect what a team thinks about every race in a few queries."""

from collections import defaultdict
from datetime import date
from statistics import fmean
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from skadi.catalog.models import Race
from skadi.history.models import PastRace
from skadi.scoring.saved import Panel
from skadi.scoring.signals import Opinion
from skadi.scoring.voices import Voices
from skadi.season.models import Enrollment, TeamRace
from skadi.social.models import Rating

type Attendance = dict[str, dict[int, int]]


def _imported(db: Session, team_id: UUID) -> Attendance:
    """Count the athletes of the import, which knows no sections."""
    found: defaultdict[str, dict[int, int]] = defaultdict(dict)
    imported = db.execute(
        select(PastRace.series_key, PastRace.year, func.sum(PastRace.athletes))
        .where(PastRace.team_id == team_id, PastRace.series_key.is_not(None))
        .group_by(PastRace.series_key, PastRace.year)
    )
    for key, year, count in imported:
        if key is not None:
            found[key][year] = int(count)
    return found


def attendance(
    db: Session, team_id: UUID, today: date, section_id: UUID | None = None
) -> Attendance:
    """Count the athletes by series and year, from the import and from finished seasons.

    For a section, only its own races of the seasons count.
    """
    found = _imported(db, team_id) if section_id is None else {}
    seasons = (
        select(Race.series_key, Race.start_date, func.count())
        .join(TeamRace, TeamRace.race_id == Race.id)
        .join(Enrollment, Enrollment.team_race_id == TeamRace.id)
        .where(TeamRace.team_id == team_id, Race.start_date < today)
        .where(Enrollment.status.in_(("enrolled", "confirmed")))
        .group_by(Race.id)
    )
    if section_id is not None:
        seasons = seasons.where(TeamRace.section_id == section_id)
    for key, day, count in db.execute(seasons):
        years = found.setdefault(key, {})
        # The same year can be in both. The larger number is the complete one.
        years[day.year] = max(years.get(day.year, 0), count)
    return found


class Opinions:
    """The opinions of one team, or of one of its sections, ready to look up."""

    def __init__(self, db: Session, panel: Panel, today: date) -> None:
        """Read everything once."""
        self._panel, team_id = panel, panel.team.id
        self._attendance = attendance(db, team_id, today)
        self._voices = Voices(db, panel)
        self._by_series: defaultdict[str, list[float]] = defaultdict(list)
        self._by_organizer: defaultdict[str, list[float]] = defaultdict(list)
        for rating in db.scalars(select(Rating).where(Rating.team_id == team_id)):
            self._by_series[rating.series_key].append(rating.overall)
            if rating.organizer:
                self._by_organizer[rating.organizer].append(rating.overall)
        imported = select(PastRace).where(PastRace.team_id == team_id, PastRace.rating.is_not(None))
        for past in db.scalars(imported):
            if past.series_key is not None and past.rating is not None:
                self._by_series[past.series_key].append(past.rating)
        rows = db.scalars(select(TeamRace).where(TeamRace.team_id == team_id))
        self._decided = {row.race_id: row for row in rows}

    def _decision(self, race_id: UUID) -> TeamRace | None:
        """Return what the team or the section decided. A decision of another section is not one."""
        row = self._decided.get(race_id)
        return row if row and self._panel.considers(row.section_id) else None

    def _rating(self, race: Race, organizer: str | None) -> float | None:
        """Average the ratings of the series, or else of the organizer."""
        marks = self._by_series.get(race.series_key) or self._by_organizer.get(organizer or "")
        return fmean(marks) if marks else None

    def about(self, race: Race, organizer: str | None) -> Opinion:
        """Return the opinion about one race."""
        votes = self._voices.about(race)
        return Opinion(
            votes=fmean(votes) / 2 if votes else None,
            rating=self._rating(race, organizer),
            attendance=self._attendance.get(race.series_key, {}),
        )

    def stage(self, race_id: UUID) -> str | None:
        """Return what the team decided about a race."""
        row = self._decided.get(race_id)
        return row.stage if row else None

    def chosen(self) -> set[UUID]:
        """Return the races of the season."""
        found = {race_id: self._decision(race_id) for race_id in self._decided}
        return {race_id for race_id, row in found.items() if row and row.stage == "selected"}
