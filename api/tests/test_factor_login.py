"""Sign in with a password and a code."""

import logging
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace

import pytest
from pydantic import SecretStr

from factors import answer, ask, count, refused, turn_on
from kit import Town
from people import PHRASE, Json, Person
from skadi.auth import console, factor
from skadi.auth.models import AuthSession, LoginChallenge, RecoveryCode
from skadi.auth.schemas import Tokens


def _stranger(town: Town, owner: Person) -> Person:
    """Return somebody else who knows the address and the password."""
    stranger = town.visitor()
    stranger.email = owner.email
    return stranger


def test_the_password_alone_opens_nothing(town: Town) -> None:
    """No cookie, no token, and no session row."""
    ana = town.person("Ana")
    turn_on(town, ana)
    before = count(town, AuthSession)
    stranger = _stranger(town, ana)
    ask(stranger)
    ask(stranger, "mobile")
    assert not stranger.http.cookies
    assert count(town, AuthSession) == before
    assert stranger.refused("GET", "/auth/me", status=401) == "unauthenticated"


def test_a_browser_and_a_phone_sign_in_with_a_code(town: Town) -> None:
    """The browser gets a cookie, the phone its tokens, which it can renew."""
    ana = town.person("Ana")
    phone = turn_on(town, ana)
    assert answer(ana, ask(ana), phone.fresh()).tokens is None
    device = _stranger(town, ana)
    tokens = answer(device, ask(device, "mobile"), phone.fresh()).tokens
    assert tokens is not None
    assert not device.http.cookies
    renewed = device.send("POST", "/auth/refresh", {"refresh_token": tokens.refresh_token}, Tokens)
    assert renewed.access_token != tokens.access_token


def test_a_code_works_once(town: Town) -> None:
    """Also when somebody reads it over a shoulder and is quick, or at the end of the leeway."""
    ana = town.person("Ana")
    phone = turn_on(town, ana)
    code = phone.fresh()
    answer(ana, ask(ana), code)
    thief = _stranger(town, ana)
    challenge = ask(thief)
    assert refused(thief, challenge, code) == "wrong_code"
    town.pass_time(seconds=30)
    assert refused(thief, challenge, code) == "wrong_code"
    town.pass_time(seconds=31)
    assert refused(thief, challenge, code) == "wrong_code"


def test_a_challenge_works_once_and_for_five_minutes(town: Town) -> None:
    """A used, old, or invented one says the same."""
    ana = town.person("Ana")
    phone = turn_on(town, ana)
    used, late = ask(ana), ask(ana)
    answer(ana, used, phone.fresh())
    assert refused(ana, used, phone.fresh()) == "challenge_over"
    assert refused(ana, "invented", phone.code()) == "challenge_over"
    town.pass_time(minutes=5)
    assert refused(ana, late, phone.code()) == "challenge_over"
    town.pass_time(hours=1)
    town.work()
    assert count(town, LoginChallenge) == 0


def test_a_code_of_another_account_does_not_fit(town: Town) -> None:
    """Neither the code of the app nor a recovery code."""
    ana, rui = town.person("Ana"), town.person("Rui")
    turn_on(town, ana)
    other = turn_on(town, rui)
    challenge = ask(ana)
    assert refused(ana, challenge, other.fresh()) == "wrong_code"
    assert refused(ana, challenge, other.paper[0]) == "wrong_code"


def test_a_recovery_code_works_once(town: Town) -> None:
    """In any way of writing it, and the owner gets a mail."""
    ana = town.person("Ana")
    phone = turn_on(town, ana)
    answer(ana, ask(ana), f" {phone.paper[0].lower().replace('-', ' ')} ")
    assert refused(ana, ask(ana), phone.paper[0]) == "wrong_code"
    assert count(town, RecoveryCode) == 9
    town.work()
    assert town.world.mails[-1].subject == "Código de recuperação usado"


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
    said = " ".join(record.getMessage() for record in caplog.records)
    assert said.count('"login_refused", "code": "wrong_code"') == 10
    assert '"kind": "code-challenge"' in said
    assert '"kind": "code-account"' in said
    assert "000000" not in said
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


def test_a_new_password_does_not_replace_the_code(town: Town) -> None:
    """A stolen mailbox alone is not enough, and a pending sign-in ends."""
    ana = town.person("Ana")
    phone = turn_on(town, ana)
    pending = ask(ana)
    ana.call("POST", "/auth/password/forgot", {"email": ana.email}, 202)
    reset: Json = {"token": town.link(ana.email), "password": PHRASE}
    ana.call("POST", "/auth/password/reset", reset, 204)
    assert refused(ana, pending, phone.fresh()) == "challenge_over"
    town.work()
    assert town.world.mails[-1].subject == "Palavra-passe alterada"
    answer(ana, ask(ana), phone.code())


def test_a_disabled_account_cannot_finish(town: Town) -> None:
    """Also when the password was given before."""
    ana = town.person("Ana")
    phone = turn_on(town, ana)
    pending = ask(ana)
    console.run(town.app, ["disable", ana.email])
    assert refused(ana, pending, phone.fresh()) == "challenge_over"


def test_only_one_of_two_requests_gets_a_code(town: Town) -> None:
    """Both have the password, and both send the same code at the same time."""
    ana = town.person("Ana")
    phone = turn_on(town, ana)
    both = [_stranger(town, ana), _stranger(town, ana)]
    asked = [(person, ask(person)) for person in both]
    code = phone.fresh()

    def finish(pair: tuple[Person, str]) -> int:
        """Send the code and return the status."""
        body = {"challenge": pair[1], "code": code}
        return pair[0].http.post("/api/v1/auth/login/code", json=body).status_code

    with ThreadPoolExecutor(2) as pool:
        assert sorted(pool.map(finish, asked)) == [200, 401]


def test_a_change_of_the_audit_secret_keeps_the_factor(town: Town) -> None:
    """The hourly job encrypts the key again, and then the old secret is not needed."""
    ana = town.person("Ana")
    phone = turn_on(town, ana)
    old, new = town.app.settings.audit_secret, SecretStr("n" * 32)
    both = town.app.settings.model_copy(update={"audit_secret": new, "audit_secret_previous": old})
    only = both.model_copy(update={"audit_secret_previous": SecretStr("")})
    with town.app.sessions() as db:
        assert not factor.prove(replace(town.app, settings=only), db, ana.id, phone.fresh())
        db.rollback()
        factor.change_keys(replace(town.app, settings=only), db, {})
        factor.change_keys(replace(town.app, settings=both), db, {})
        assert factor.prove(replace(town.app, settings=only), db, ana.id, phone.code())
        db.commit()
        # Between the change and the job, a sign-in works too.
        assert factor.prove(replace(town.app, settings=both), db, ana.id, phone.fresh())


def test_a_recovery_code_needs_no_setting(town: Town) -> None:
    """So a lost `AUDIT_SECRET` locks nobody out who kept the paper."""
    ana = town.person("Ana")
    phone = turn_on(town, ana)
    other = town.app.settings.model_copy(update={"audit_secret": SecretStr("x" * 32)})
    with town.app.sessions() as db:
        assert factor.prove(replace(town.app, settings=other), db, ana.id, phone.paper[3])
