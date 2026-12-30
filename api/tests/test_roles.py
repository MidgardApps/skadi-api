"""Who may call which route of a team. Every route is in one place: here, or open to members."""

import re
from collections.abc import Iterator
from uuid import uuid4

from pydantic import BaseModel

from kit import Town
from people import Person
from sections import add, club, ident, put

# For the admins of a section too, but only for what is theirs.
SECTION = """
DELETE /invitations/{invitation_id}
DELETE /league/runs/{run_id}/hidden
DELETE /season/{race_id}
GET /budget
GET /invitations
GET /reviews
GET /season/{race_id}/enrollments
GET /season/{race_id}/wanted
GET /sections/{section_id}/ranking
GET /sections/{section_id}/scoring
PATCH /enrollments/{enrollment_id}
POST /enrollments/progress
POST /invitations
POST /races
POST /races/{race_id}/results
POST /results/layout
POST /sections/{section_id}/ranking/preview
PUT /league/runs/{run_id}/hidden
PUT /races/{race_id}/circuits
PUT /season/{race_id}
PUT /sections/{section_id}/scoring
"""
# For the admins of the team.
TEAM = """
DELETE /history/{past_id}
DELETE /races/{race_id}
DELETE /sections/{section_id}
GET /ranking
GET /refunds
GET /scoring
POST /envelopes/ask
POST /envelopes/exported
POST /envelopes/open
POST /history
POST /key
POST /key/{version}/wraps
POST /ranking/preview
POST /refunds/{refund_id}/open
POST /sections
PUT
PUT /history/{past_id}
PUT /history/{past_id}/series
PUT /members/{user_id}
PUT /races/{race_id}
PUT /refunds/{refund_id}/state
PUT /scoring
PUT /sections/{section_id}
"""
OWNER = """
POST /delete
PUT /owner
"""
# An athlete may call this one for the own place only (test_section_members.py).
OWN_PLACE = "PUT /sections/{section_id}/members/{user_id}"
_TEAM = "/api/v1/teams/{team_id}"


class _Document(BaseModel):
    """The part of an OpenAPI document that lists the routes."""

    paths: dict[str, dict[str, object]]


class _Refusal(BaseModel):
    """The part of an error that names its reason."""

    code: str


def _routes(town: Town) -> Iterator[str]:
    """Yield method and path of every route of a team."""
    document = town.visitor().get("/openapi.json", _Document)
    for path, methods in document.paths.items():
        if path.startswith(_TEAM):
            for method in methods:
                yield f"{method.upper()} {path.removeprefix(_TEAM)}".strip()


def _lines(text: str) -> set[str]:
    """Read one of the lists above."""
    return set(text.strip().splitlines())


def _refusal(person: Person, team: str, section: str, route: str) -> str:
    """Call a route with unknown ids, and return why it was refused for a role, or nothing."""
    method, _, path = route.partition(" ")
    path = re.sub(r"\{\w+\}", str(uuid4()), path.replace("{section_id}", ident(section)))
    if path == "/budget":
        path += f"?year=2027&section_id={ident(section)}"
    headers = {"x-csrf-token": person.csrf}
    reply = person.http.request(method, f"/api/v1{team}{path}", json={}, headers=headers)
    assert reply.status_code < 500, f"{route}: {reply.text}"
    if reply.status_code != 403:
        return ""
    return _Refusal.model_validate_json(reply.content).code


def test_every_list_names_real_routes(town: Town) -> None:
    """A route that is gone, or that is in two lists, is a mistake here."""
    lists = [_lines(text) for text in (SECTION, TEAM, OWNER)]
    assert set().union(*lists) <= set(_routes(town))
    assert sum(map(len, lists)) == len(set().union(*lists))


def test_each_role_reaches_its_routes(town: Town) -> None:
    """An athlete, an admin of one section, one of two, an admin of the team, and the owner."""
    ana, rui, eva, team, trail = club(town)
    road = add(ana, team, "Estrada", "road")
    zoe, ivo = town.person("Zoe"), town.person("Ivo")
    for person in (zoe, ivo):
        ana.call("POST", f"{team}/invitations", {"email": person.email}, 201)
        token = town.link(person.email)
        person.call("POST", "/invitations/accept", {"token": token})
    for section in (trail, road):
        put(ana, section, zoe, "admin")
    ana.call("PUT", f"{team}/members/{ivo.id}", {"role": "admin"}, 204)
    section_routes, team_routes, owner = _lines(SECTION), _lines(TEAM), _lines(OWNER)
    for route in sorted(set(_routes(town)) - {OWN_PLACE} - owner):
        closed = route in team_routes
        expected = (
            (eva, closed or route in section_routes),
            (rui, closed),
            (zoe, closed),
            (ivo, False),
        )
        for person, refused in expected:
            # What an admin of the team calls works, so it gets a section that nobody has.
            section = str(uuid4()) if person is ivo else trail
            found = _refusal(person, team, section, route)
            assert (found == "admin_only") == refused, f"{person.email} {route}: {found}"
        if "{section_id}" in route and route in section_routes:
            assert _refusal(rui, team, road, route) == "admin_only", route
            assert _refusal(zoe, team, road, route) == "", route
    for route in owner:
        codes = [_refusal(who, team, trail, route) for who in (eva, rui, ivo, ana)]
        assert codes[:3] == ["admin_only", "admin_only", "owner_only"], route
        assert codes[3] == "", route
