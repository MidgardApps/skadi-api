"""What the log says about refused sign-ins. scripts/watch-refusals.sh counts these lines."""

import json
import logging

import pytest

from kit import Town
from people import Json


def test_refused_sign_ins_are_logged_without_a_person(
    town: Town, caplog: pytest.LogCaptureFixture
) -> None:
    """A wrong password, a missing account, and a limit. No line names an address."""
    ana = town.person("Ana")
    wrong: Json = {"email": ana.email, "password": "wrong"}
    nobody: Json = {"email": "nobody@example.org", "password": "wrong"}
    caplog.clear()
    with caplog.at_level(logging.INFO, logger="skadi"):
        ana.refused("POST", "/auth/login", nobody, 401)
        for _ in range(5):
            ana.refused("POST", "/auth/login", wrong, 401)
        ana.refused("POST", "/auth/login", wrong, 429)
    lines = [json.loads(line.message) for line in caplog.records if line.name == "skadi"]
    for line in lines:
        del line["timestamp"]
    assert lines == [
        *[{"event": "login_refused", "code": "invalid_credentials"}] * 6,
        {"event": "attempts_blocked", "kind": "login-pair"},
    ]
