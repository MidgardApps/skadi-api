"""Two requests about the second factor at the same instant."""

from concurrent.futures import ThreadPoolExecutor

from authenticator import Authenticator
from factors import ask, begin, count, turn_on
from kit import Town
from passkey_steps import add, confirm, methods_of, options_for
from people import PHRASE, Json, Person
from skadi.auth.models import AuthSession, RecoveryCode
from skadi.auth.one_time import code_of, step_of
from skadi.auth.passkey_schemas import PasskeySetup
from skadi.auth.schemas import FactorView


def _status(person: Person, path: str, body: Json) -> int:
    """Send a request and return its status."""
    headers = {"x-csrf-token": person.csrf}
    return person.http.post(f"/api/v1{path}", json=body, headers=headers).status_code


def _both(person: Person, *requests: tuple[str, Json]) -> list[int]:
    """Send two requests together."""
    with ThreadPoolExecutor(2) as pool:
        replies = [pool.submit(_status, person, path, body) for path, body in requests]
    return sorted(reply.result() for reply in replies)


def test_one_answer_opens_one_session(town: Town) -> None:
    """The question is used up by the first request."""
    ana, key = town.person("Ana"), Authenticator()
    add(ana, key)
    before = count(town, AuthSession)
    challenge = ask(ana)
    body: Json = {"challenge": challenge, "passkey": key.sign(options_for(ana, challenge))}
    assert _both(ana, *[("/auth/login/passkey", body)] * 2) == [200, 401]
    assert count(town, AuthSession) == before + 1


def test_two_first_methods_make_one_set_of_codes(town: Town) -> None:
    """The first one ends what the other one started without a proof."""
    ana = town.person("Ana")
    secret = begin(ana)
    body: Json = {"password": PHRASE}
    options = ana.send("POST", "/auth/factor/passkeys/setup", body, PasskeySetup)
    made: Json = {**Authenticator().make(options)}
    code: Json = {"code": code_of(secret, step_of(town.world.now))}
    first, last = _both(ana, ("/auth/factor/passkeys", made), ("/auth/factor/confirm", code))
    assert first in (200, 201)
    assert last in (409, 422)
    assert count(town, RecoveryCode) == 10


def test_two_methods_do_not_go_together(town: Town) -> None:
    """Whoever comes second has a proof that no longer counts, so one method stays."""
    ana, key = town.person("Ana"), Authenticator()
    phone = turn_on(town, ana)
    add(ana, key, code=phone.fresh())
    town.pass_time(minutes=15)
    (row,) = ana.get("/auth/factor", FactorView).passkeys
    by_key, by_code = confirm(ana, key), phone.fresh()
    replies = _both(
        ana,
        ("/auth/factor/app/remove", by_key),
        (f"/auth/factor/passkeys/{row.id}/remove", {"password": PHRASE, "code": by_code}),
    )
    on, app, names, left = methods_of(ana)
    assert replies == [204, 403]
    assert (on, left) == (True, 10)
    assert app != bool(names)
