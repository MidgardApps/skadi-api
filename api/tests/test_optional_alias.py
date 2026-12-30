"""An account without a name, and what the others see of it."""

import re

import pytest
from pydantic import TypeAdapter

from kit import Town
from people import PHRASE, Json, Person
from skadi.auth import console
from skadi.auth.schemas import Me
from skadi.teams.member_routes import MemberView

_MEMBERS = TypeAdapter(list[MemberView])
_LABEL = re.compile(r"Atleta \d{5}")


def _nameless(town: Town, team: str, admin: Person, email: str) -> Person:
    """Bring somebody into a team who gives no name."""
    admin.call("POST", f"{team}/invitations", {"email": email}, 201)
    person = town.visitor()
    person.email = email
    person.call(
        "POST", "/invitations/register", {"token": town.link(email), "password": PHRASE}, 204
    )
    person.sign_in()
    return person


def test_an_account_works_without_a_name(town: Town) -> None:
    """Registered by the person or by the operator."""
    for email in ("rita@example.org", "gil@example.org"):
        person = town.visitor()
        person.email = email
        if email.startswith("rita"):
            person.call("POST", "/auth/register", {"email": email, "password": PHRASE}, 202)
        else:
            console.run(town.app, ["invite", email])
        proof: Json = {"token": town.link(email), "password": PHRASE}
        person.call("POST", "/auth/verify", proof, 204)
        person.sign_in()
        me = person.get("/auth/me", Me)
        assert _LABEL.fullmatch(me.alias) and not me.alias_chosen


def test_two_people_without_a_name_can_be_told_apart(town: Town) -> None:
    """Each label stays the same, and holds nothing of the address or the id."""
    ana = town.person("Ana")
    team = town.team(ana)
    people = [_nameless(town, team, ana, f"atleta{n}@example.org") for n in range(2)]
    seen = {
        row.user_id: row.alias
        for row in _MEMBERS.validate_json(ana.call("GET", f"{team}/members").content)
    }
    assert seen[people[0].id] != seen[people[1].id]
    for person in people:
        person.sign_in()
        assert person.get("/auth/me", Me).alias == seen[person.id]


def test_a_name_can_be_chosen_and_taken_back(town: Town) -> None:
    """A label that is there stays."""
    ana = town.person("Ana")
    assert ana.get("/auth/me", Me).alias_chosen
    label = ana.send("PATCH", "/auth/me", {"alias": None}, Me)
    assert _LABEL.fullmatch(label.alias) and not label.alias_chosen
    assert ana.send("PATCH", "/auth/me", {"alias": None}, Me).alias == label.alias
    assert ana.send("PATCH", "/auth/me", {"alias": "Loba"}, Me).alias_chosen
    assert ana.refused("PATCH", "/auth/me", {}, 422) == "invalid_request"


def test_a_label_that_is_taken_is_not_given_twice(
    town: Town, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Also when somebody chose it as a name."""
    ana, rui = town.person("Ana"), town.person("Rui")
    ana.call("PATCH", "/auth/me", {"alias": "Atleta 10007"})
    drawn = iter((7, 7, 8))
    monkeypatch.setattr("skadi.auth.labels.secrets.randbelow", lambda _limit: next(drawn))
    assert rui.send("PATCH", "/auth/me", {"alias": None}, Me).alias == "Atleta 10008"


def test_a_stranger_who_registered_first_leaves_no_name(town: Town) -> None:
    """The invited person gave none, so there is a label."""
    ana = town.person("Ana")
    team = town.team(ana)
    squat: Json = {"email": "rui@example.org", "alias": "Outro", "password": PHRASE}
    town.visitor().call("POST", "/auth/register", squat, 202)
    town.work()
    rui = _nameless(town, team, ana, "rui@example.org")
    assert _LABEL.fullmatch(rui.get("/auth/me", Me).alias)
