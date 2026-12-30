"""Who opens the pages for the whole app, and what stays closed for an app admin."""

import re
from uuid import uuid4

from admins import keeper
from factors import turn_on
from kit import Town
from people import Json
from skadi.auth import console
from skadi.auth.schemas import Me
from test_roles import _Document


def _routes(town: Town, start: str) -> list[tuple[str, str]]:
    """List method and path of the routes under an address."""
    paths = town.visitor().get("/openapi.json", _Document).paths
    return [
        (method.upper(), re.sub(r"\{\w+\}", str(uuid4()), path.removeprefix("/api/v1")))
        for path, methods in paths.items()
        if path.startswith(f"/api/v1{start}")
        for method in methods
    ]


def test_for_everybody_else_there_is_no_page(town: Town) -> None:
    """Not even for the owner of a team, and nobody learns that the pages exist."""
    ana = town.person("Ana")
    town.team(ana)
    routes = _routes(town, "/admin")
    assert len(routes) == 13
    for method, path in routes:
        assert ana.refused(method, path, {} if method != "GET" else None, 404) == "not_found", path
        reply = town.visitor().http.request(method, f"/api/v1{path}", json={})
        assert reply.status_code == 401, path


def test_an_app_admin_needs_a_second_factor_in_this_session(town: Town) -> None:
    """The setting for the admins of teams makes no difference here."""
    nora = town.person("Nora")
    said = console.run(town.app, ["make-admin", nora.email])
    assert "second factor" in said
    assert nora.get("/auth/me", Me).app_admin
    assert nora.refused("GET", "/admin/accounts") == "second_factor_needed"
    turn_on(town, nora)
    nora.call("GET", "/admin/accounts")
    console.run(town.app, ["remove-admin", nora.email])
    assert nora.refused("GET", "/admin/accounts", status=404) == "not_found"
    assert not nora.get("/auth/me", Me).app_admin


def test_an_app_admin_reads_nothing_of_a_team(town: Town) -> None:
    """For a team, running the app is worth nothing."""
    admin, ana = keeper(town), town.person("Ana")
    team = town.team(ana)
    for method, path in _routes(town, "/teams/{team_id}"):
        real = re.sub(r"^/teams/[^/]+", team, path)
        body: Json | None = {} if method != "GET" else None
        assert admin.person.refused(method, real, body, 404) == "not_found", path
