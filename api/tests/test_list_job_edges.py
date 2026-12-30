"""Lists that are not understood, typed results, and sites that fail."""

from sqlalchemy import select

from kit import Town
from list_kit import clock, record_list, runner, table
from list_race import LIST, ListRace
from people import Json
from sections import add, of_section, put
from skadi.jobs.models import Job
from skadi.lists.roles import ColumnRoles
from skadi.llm.models import ListLayout


def test_an_unread_list_goes_to_who_decides(listed: ListRace) -> None:
    """The admins of the team and of the section, once."""
    eva = listed.town.person("Eva")
    listed.ana.call("POST", f"{listed.team}/invitations", {"email": eva.email}, 201)
    eva.call("POST", "/invitations/accept", {"token": listed.town.link(eva.email)})
    trail = add(listed.ana, listed.team, "Trail")
    put(listed.ana, trail, eva, "admin")
    listed.ana.call("PUT", listed.path.replace("/races/", "/season/"), of_section(trail))
    listed.name(listed.rui, runner(7))
    listed.web.pages[LIST] = table(["#", "Quem", "T"], [["1", runner(7), clock(1)]] * 5)
    listed.after(4)
    listed.after(1)
    assert listed.results() == []
    assert [listed.told(who) for who in (listed.ana, eva, listed.rui)] == [
        ["results_unread"],
        ["results_unread"],
        [],
    ]


def test_the_model_helps_with_an_unknown_list(listed: ListRace) -> None:
    """Its answer is about columns, so the rows are read here."""
    listed.name(listed.rui, runner(3))
    rows = [[str(n), runner(n), clock(n)] for n in range(1, 9)]
    listed.web.pages[LIST] = table(["#", "Quem", "T"], rows)
    listed.web.roles = ColumnRoles(name=[1], time=2, rank=0)
    listed.after(4)
    assert [(found.seconds, found.overall_rank) for found in listed.results()] == [(2421, 3)]


def test_a_typed_result_stays(listed: ListRace) -> None:
    """Also when the athlete types it while the list is being read."""
    listed.name(listed.rui, runner(7))
    listed.web.pages[LIST] = record_list(1, 60)
    typed: Json = {"distance_km": 25.0, "seconds": 5000}

    def enter() -> None:
        """Type the result in the app."""
        listed.rui.call("PUT", f"{listed.path}/results/me", typed)

    listed.web.before_reply = enter
    listed.after(4)
    assert [found.seconds for found in listed.results()] == [5000]
    assert listed.told(listed.rui) == []


def test_a_page_that_fails_is_tried_again(listed: ListRace) -> None:
    """A site can be down for a while."""
    listed.name(listed.rui, runner(7))
    listed.after(4)
    assert listed.results() == []
    listed.web.pages[LIST] = record_list(1, 60)
    listed.town.pass_time(minutes=2)
    listed.town.work()
    assert len(listed.results()) == 1


def test_nothing_is_planned_while_it_is_off(town: Town) -> None:
    """The setting is off by default."""
    town.work()
    with town.app.sessions() as db:
        kinds = set(db.scalars(select(Job.kind)))
    assert kinds and not kinds & {"results", "results_plan"}


def test_the_browser_asks_about_an_uploaded_list(listed: ListRace) -> None:
    """Only who decides about races, and only with masked columns."""
    columns = [{"header": "Quem", "shapes": ["Aaaa Aaaa"]}, {"shapes": ["99:99"]}]
    question = {"platform": "upload", "columns": columns}
    url = f"{listed.team}/results/layout"
    assert b"layout_unknown" in listed.ana.post_json(url, question, 503)
    listed.town.work()
    # Nobody chose a model, so the worker cannot say it either.
    assert b"layout_unknown" in listed.ana.post_json(url, question, 503)
    with listed.town.app.sessions() as db:
        layout = db.scalars(select(ListLayout)).one()
        layout.state, layout.roles = "known", '{"name": [0], "time": 1}'
        db.commit()
    assert ColumnRoles.model_validate_json(listed.ana.post_json(url, question, 200)).time == 1
    assert b"admin_only" in listed.rui.post_json(url, question, 403)
    readable = {"platform": "upload", "columns": [{"shapes": ["Rita Lobo"]}, {}]}
    assert b"invalid_request" in listed.ana.post_json(url, readable, 422)
