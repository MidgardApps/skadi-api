"""With the rule on, an admin without a second factor is an athlete."""

import re
from collections.abc import Iterator
from uuid import uuid4

import pytest
from fastapi.dependencies.models import Dependant
from fastapi.routing import APIRoute, iter_route_contexts
from fastapi.testclient import TestClient

from factors import answer, ask, turn_on
from kit import Town
from people import PHRASE, Json, Person
from skadi.app import create_app
from skadi.auth.schemas import Me
from skadi.deps import Context
from skadi.teams.access import get_admin, get_lead
from skadi.teams.routes import TeamView
from skadi.teams.section_routes import SectionView


@pytest.fixture
def strict(town: Town) -> Town:
    """The application with the rule."""
    settings = town.app.settings.model_copy(update={"admin_second_factor": True})
    old = town.app
    app = Context(settings, old.sessions, old.send_mail, old.fetch, old.push, old.now)
    return Town(create_app(settings, app), app, town.world)


def _needs(dependant: Dependant) -> bool:
    """Tell whether a route is only for the admins of a team or of a section."""
    return dependant.call in (get_admin, get_lead) or any(map(_needs, dependant.dependencies))


def _admin_routes(town: Town) -> Iterator[tuple[str, str]]:
    """Yield method and path of every route for admins."""
    for context in iter_route_contexts(town.http_app.routes):
        route = context.route
        if isinstance(route, APIRoute) and _needs(route.dependant):
            for method in route.methods or ():
                yield method, route.path.removeprefix("/api/v1")


def test_every_admin_route_waits_for_the_factor(strict: Town) -> None:
    """Read from the application, so a new route is in this test at once."""
    ana = strict.person("Ana")
    team = strict.team(ana).removeprefix("/teams/")
    found = list(_admin_routes(strict))
    assert len(found) >= 25
    for method, path in found:
        target = re.sub(r"\{\w+\}", str(uuid4()), path.replace("{team_id}", team))
        assert ana.refused(method, target, {}) == "second_factor_needed", (method, path)


def _view(person: Person, team: str) -> tuple[str, bool, int, bool]:
    """Return what the team says about the caller."""
    view = person.get(team, TeamView)
    # The web app reads the role from the account.
    assert [one.role for one in person.get("/auth/me", Me).teams] == [view.role]
    return view.role, view.owner, len(view.leads), view.second_factor_needed


def test_the_factor_gives_the_rights_back(strict: Town) -> None:
    """In the session that turned it on, and in each one that gave a code."""
    ana = strict.person("Ana")
    team = strict.team(ana)
    assert _view(ana, team) == ("athlete", False, 0, True)
    phone = turn_on(strict, ana)
    assert _view(ana, team) == ("admin", True, 0, False)
    ana.call("GET", f"{team}/invitations")
    answer(ana, ask(ana), phone.fresh())
    assert _view(ana, team) == ("admin", True, 0, False)
    off: Json = {"password": PHRASE, "code": phone.fresh()}
    ana.call("POST", "/auth/factor/off", off, 204)
    assert _view(ana, team) == ("athlete", False, 0, True)


def test_an_admin_without_it_sees_what_an_athlete_sees(strict: Town) -> None:
    """The addresses of the members stay hidden, and nobody else can be removed."""
    ana, rui = strict.person("Ana"), strict.person("Rui")
    turn_on(strict, ana)
    team = strict.team(ana, rui)
    rui.call("PUT", f"{team}/profiles/me/address", {"consent_version": 1}, 204)
    assert rui.email in ana.call("GET", f"{team}/members").text
    bea = strict.person("Bea")
    ana.call("POST", f"{team}/invitations", {"email": bea.email, "role": "admin"}, 201)
    bea.call("POST", "/invitations/accept", {"token": strict.link(bea.email)})
    assert _view(bea, team) == ("athlete", False, 0, True)
    assert rui.email not in bea.call("GET", f"{team}/members").text
    assert bea.refused("DELETE", f"{team}/members/{rui.id}") == "second_factor_needed"
    # An athlete still gets the answer of before, and an admin may leave without a factor.
    assert rui.refused("DELETE", f"{team}/members/{bea.id}", status=404) == "not_found"
    assert rui.refused("GET", f"{team}/invitations") == "admin_only"
    bea.call("DELETE", f"{team}/members/{bea.id}", status=204)


def test_the_admin_of_a_section_needs_it_too(strict: Town) -> None:
    """An athlete without a section does not."""
    ana, rui = strict.person("Ana"), strict.person("Rui")
    turn_on(strict, ana)
    team = strict.team(ana, rui)
    assert _view(rui, team) == ("athlete", False, 0, False)
    section = ana.send("POST", f"{team}/sections", {"name": "Trail"}, SectionView, 201)
    place = f"{team}/sections/{section.id}/members/{rui.id}"
    ana.call("PUT", place, {"role": "admin"}, 204)
    assert _view(rui, team) == ("athlete", False, 0, True)
    turn_on(strict, rui)
    assert _view(rui, team) == ("athlete", False, 1, False)


def test_without_the_rule_nothing_changes(town: Town) -> None:
    """The rule comes with a later release, after the web app can turn a factor on."""
    ana = town.person("Ana")
    team = town.team(ana)
    assert _view(ana, team) == ("admin", True, 0, False)
    ana.call("GET", f"{team}/invitations")


def test_the_owner_passes_the_team_on_with_a_code(town: Town) -> None:
    """The same for the end of the team. Without a factor nothing changes."""
    ana, rui = town.person("Ana"), town.person("Rui")
    team = town.team(ana, rui)
    ana.call("PUT", f"{team}/members/{rui.id}", {"role": "admin"}, 204)
    phone = turn_on(town, ana)
    heir: Json = {"user_id": str(rui.id)}
    assert ana.refused("PUT", f"{team}/owner", heir) == "wrong_password"
    assert ana.refused("PUT", f"{team}/owner", {**heir, "password": PHRASE}) == "code_needed"
    end: Json = {"password": PHRASE}
    assert ana.refused("POST", f"{team}/delete", end) == "code_needed"
    ana.call("PUT", f"{team}/owner", {**heir, "password": PHRASE, "code": phone.fresh()}, 204)
    rui.call("PUT", f"{team}/owner", {"user_id": str(ana.id)}, 204)
    town.pass_time(minutes=15)
    ana.call("POST", f"{team}/delete", {**end, "code": phone.fresh()}, 204)


def test_an_old_session_and_an_old_refresh_token_give_no_rights(strict: Town) -> None:
    """They end when the factor is turned on, and a copy of the cookie with them."""
    ana = strict.person("Ana")
    team = strict.team(ana)
    old = Person(TestClient(strict.http_app, base_url="https://testserver"), ana.email)
    old.sign_in()
    assert old.refused("GET", f"{team}/invitations") == "second_factor_needed"
    turn_on(strict, ana)
    assert old.refused("GET", f"{team}/invitations", status=401) == "unauthenticated"
    assert ana.get("/auth/me", Me).id == ana.id
