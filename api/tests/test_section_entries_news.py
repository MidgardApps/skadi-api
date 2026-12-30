"""Reminders and the calendar of a race that two sections have."""

from datetime import timedelta

from sqlalchemy import select

from calendar_kit import make_facts
from kit import Town
from sections import of_section
from skadi.notices.models import Notice
from skadi.notices.settings_routes import ChannelsView
from two_sections import go, shared


def test_only_who_has_not_decided_hears_about_a_deadline(town: Town) -> None:
    """Eva goes with one section, so the deadline of the other says nothing to her."""
    club = shared(town, make_facts(start=town.world.now.date() + timedelta(days=9)))
    ends = (town.world.now + timedelta(days=1)).isoformat()
    for leader, entry, section in (
        (club.rui, club.of_trail, club.trail),
        (club.ze, club.of_road, club.road),
    ):
        leader.call("PUT", f"{club.race}?entry_id={entry}", of_section(section, deadline=ends))
    address = club.eva.send("POST", "/me/notices/calendar", None, ChannelsView).calendar_url
    feed = str(address).partition("/api/v1")[2]
    before = club.eva.call("GET", feed).text
    go(club.eva, club.race, club.of_trail)
    after = club.eva.call("GET", feed).text
    assert (before.count("BEGIN:VEVENT"), before.count("Prazo:")) == (2, 2)
    assert (after.count("BEGIN:VEVENT"), after.count("Prazo:")) == (1, 0)
    town.pass_time(hours=1)
    town.work()
    with town.app.sessions() as db:
        told = set(db.scalars(select(Notice.user_id).where(Notice.kind == "deadline")))
    assert told == {club.rui.id, club.ze.id}
