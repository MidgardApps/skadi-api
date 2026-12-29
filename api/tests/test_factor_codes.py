"""What a code is good for, and how many guesses there are."""

import logging
from concurrent.futures import ThreadPoolExecutor

import pytest

from factors import answer, ask, refused, same_address, turn_on
from kit import Town
from people import Person


def test_a_code_works_once(town: Town) -> None:
    """Also when somebody reads it over a shoulder and is quick, or at the end of the leeway."""
    ana = town.person("Ana")
    phone = turn_on(town, ana)
    code = phone.fresh()
    answer(ana, ask(ana), code)
    thief = same_address(town, ana)
    challenge = ask(thief)
    assert refused(thief, challenge, code) == "wrong_code"
    town.pass_time(seconds=30)
    assert refused(thief, challenge, code) == "wrong_code"
    town.pass_time(seconds=31)
    assert refused(thief, challenge, code) == "wrong_code"


def test_a_code_of_another_account_does_not_fit(town: Town) -> None:
    """Neither the code of the app nor a recovery code."""
    ana, rui = town.person("Ana"), town.person("Rui")
    turn_on(town, ana)
    other = turn_on(town, rui)
    challenge = ask(ana)
    assert refused(ana, challenge, other.fresh()) == "wrong_code"
    assert refused(ana, challenge, other.paper[0]) == "wrong_code"


def _check_guesses(caplog: pytest.LogCaptureFixture) -> None:
    """The log counts every guess and names both limits, without the code."""
    said = " ".join(record.getMessage() for record in caplog.records)
    assert said.count('"login_refused", "code": "wrong_code"') == 10
    assert '"kind": "code-challenge"' in said
    assert '"kind": "code-account"' in said
    assert "000000" not in said


def test_guessing_ends_soon(town: Town, caplog: pytest.LogCaptureFixture) -> None:
    """Five codes for a challenge and ten in an hour for an account, and each one is in the log."""
    ana = town.person("Ana")
    phone = turn_on(town, ana)
    town.pass_time(seconds=60)
    with caplog.at_level(logging.INFO, "skadi"):
        first, second, third = ask(ana), ask(ana), ask(ana)
        for challenge in (first, second):
            assert [refused(ana, challenge, "000000") for _ in range(5)] == ["wrong_code"] * 5
        assert refused(ana, first, phone.code(), 429) == "too_many_attempts"
        assert refused(ana, third, phone.code(), 429) == "too_many_attempts"
    _check_guesses(caplog)
    town.pass_time(hours=1)
    answer(ana, ask(ana), phone.code())


def test_a_right_code_forgets_the_wrong_ones(town: Town) -> None:
    """Typing errors do not add up over the day."""
    ana = town.person("Ana")
    phone = turn_on(town, ana)
    for _ in range(3):
        challenge = ask(ana)
        assert [refused(ana, challenge, "000000") for _ in range(4)] == ["wrong_code"] * 4
        answer(ana, challenge, phone.fresh())


def test_only_one_of_two_requests_gets_a_code(town: Town) -> None:
    """Both have the password, and both send the same code at the same time."""
    ana = town.person("Ana")
    phone = turn_on(town, ana)
    both = [same_address(town, ana), same_address(town, ana)]
    asked = [(person, ask(person)) for person in both]
    code = phone.fresh()

    def finish(pair: tuple[Person, str]) -> int:
        """Send the code and return the status."""
        body = {"challenge": pair[1], "code": code}
        return pair[0].http.post("/api/v1/auth/login/code", json=body).status_code

    with ThreadPoolExecutor(2) as pool:
        assert sorted(pool.map(finish, asked)) == [200, 401]
