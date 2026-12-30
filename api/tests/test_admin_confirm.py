"""Each change of an app admin is confirmed."""

import pytest

from admins import keeper
from kit import Town
from people import PHRASE, Json


@pytest.mark.parametrize(
    "path", ["/block", "/unblock", "/teams", "/password-link", ""], ids=lambda text: text or "new"
)
def test_a_change_needs_the_password_and_a_code(town: Town, path: str) -> None:
    """A browser that somebody left open changes nothing. A link by mail harms nobody."""
    admin, ana = keeper(town), town.person("Ana")
    bodies: dict[str, Json] = {"/teams": {"allowed": True}, "": {"email": "rui@example.org"}}
    more = bodies.get(path, {})
    target = f"/admin/accounts/{ana.id}{path}" if path else "/admin/accounts"
    method = "PUT" if path == "/teams" else "POST"
    if path == "/password-link":
        admin.person.call(method, target, None, 202)
        return
    wrong: Json = {"password": "outra coisa qualquer", "code": admin.phone.fresh(), **more}
    assert admin.person.refused(method, target, wrong) == "wrong_password"
    alone: Json = {"password": PHRASE, **more}
    assert admin.person.refused(method, target, alone) == "code_needed"
