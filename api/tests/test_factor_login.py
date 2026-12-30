"""Sign in with a password and a code."""

from factors import answer, ask, count, refused, same_address, turn_on
from kit import Town
from people import PHRASE, Json
from skadi.auth import console
from skadi.auth.models import AuthSession, LoginChallenge
from skadi.auth.schemas import Tokens


def test_the_password_alone_opens_nothing(town: Town) -> None:
    """No cookie, no token, and no session row."""
    ana = town.person("Ana")
    turn_on(town, ana)
    before = count(town, AuthSession)
    stranger = same_address(town, ana)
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
    device = same_address(town, ana)
    tokens = answer(device, ask(device, "mobile"), phone.fresh()).tokens
    assert tokens is not None
    assert not device.http.cookies
    renewed = device.send("POST", "/auth/refresh", {"refresh_token": tokens.refresh_token}, Tokens)
    assert renewed.access_token != tokens.access_token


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


def test_a_new_password_does_not_replace_the_code(town: Town) -> None:
    """A stolen mailbox alone is not enough, and a pending sign-in ends."""
    ana = town.person("Ana")
    phone = turn_on(town, ana)
    pending = ask(ana)
    town.work()
    ana.call("POST", "/auth/password/forgot", {"email": ana.email}, 202)
    reset: Json = {"token": town.link(ana.email), "password": PHRASE}
    ana.call("POST", "/auth/password/reset", reset, 204)
    assert refused(ana, pending, phone.fresh()) == "challenge_over"
    town.work()
    assert "Palavra-passe alterada" in [mail.subject for mail in town.world.mails]
    answer(ana, ask(ana), phone.code())


def test_a_disabled_account_cannot_finish(town: Town) -> None:
    """Also when the password was given before."""
    ana = town.person("Ana")
    phone = turn_on(town, ana)
    pending = ask(ana)
    console.run(town.app, ["disable", ana.email])
    assert refused(ana, pending, phone.fresh()) == "challenge_over"
