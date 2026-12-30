"""Passwords that many people use."""

from pathlib import Path

import pytest

from kit import Town
from people import PHRASE, Json
from skadi.auth import common


@pytest.mark.parametrize(
    ("password", "known"),
    [
        ("123456789012", True),
        ("PASSWORD1234", True),
        ("Password1234", True),
        (PHRASE, False),
        ("quatro cavalos azuis correm", False),
        ("", False),
    ],
)
def test_the_list_is_searched(password: str, *, known: bool) -> None:
    """Capital letters make no difference."""
    assert common.is_common(password) is known


def test_every_entry_is_found() -> None:
    """Also the first and the last one, so the list is sorted."""
    raw = Path(common.__file__).with_name("common_passwords.bin").read_bytes()
    entries = [raw[at : at + 6] for at in range(0, len(raw), 6)]
    assert len(entries) > 40_000
    assert entries == sorted(set(entries))


def test_a_new_password_is_refused_everywhere(town: Town) -> None:
    """An account keeps the password that it has."""
    ana = town.person("Ana")
    change: Json = {"current": PHRASE, "password": "password1234"}
    assert ana.refused("POST", "/auth/password/change", change, 422) == "common_password"
    ana.call("POST", "/auth/password/forgot", {"email": ana.email}, 202)
    reset: Json = {"token": town.link(ana.email), "password": "password1234"}
    assert ana.refused("POST", "/auth/password/reset", reset, 422) == "common_password"
    # The link still works for a better one.
    ana.call("POST", "/auth/password/reset", {**reset, "password": "outra frase longa"}, 204)
