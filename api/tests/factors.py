"""An authenticator app for the tests."""

import base64
from dataclasses import dataclass

from sqlalchemy import func, select

from kit import Town
from people import PHRASE, Json, Person
from skadi.auth.one_time import code_of, step_of
from skadi.auth.schemas import FactorSetup, Me, RecoveryCodes, SignedIn
from skadi.models import Base


@dataclass
class Phone:
    """The app of one person, and the recovery codes on paper."""

    town: Town
    secret: bytes
    paper: list[str]

    def code(self, steps: int = 0) -> str:
        """Return the code of now, or of some steps from now."""
        return code_of(self.secret, step_of(self.town.world.now) + steps)

    def fresh(self) -> str:
        """Wait for a code that nobody used."""
        self.town.pass_time(seconds=60)
        return self.code()


def begin(person: Person) -> bytes:
    """Start the setup and return the key that the app reads."""
    setup = person.send("POST", "/auth/factor/setup", {"password": PHRASE}, FactorSetup)
    return base64.b32decode(setup.key)


def turn_on(town: Town, person: Person) -> Phone:
    """Turn the second factor on."""
    phone = Phone(town, begin(person), [])
    body: Json = {"code": phone.code()}
    phone.paper = person.send("POST", "/auth/factor/confirm", body, RecoveryCodes).codes
    return phone


def same_address(town: Town, owner: Person) -> Person:
    """Return somebody else who knows the address and the password."""
    stranger = town.visitor()
    stranger.email = owner.email
    return stranger


def ask(person: Person, client: str = "web") -> str:
    """Give the password and return the challenge."""
    person.csrf = ""
    body: Json = {"email": person.email, "password": PHRASE, "client": client, "device": "Pixel"}
    answer = person.send("POST", "/auth/login", body, SignedIn)
    assert answer.tokens is None
    assert answer.challenge is not None
    return answer.challenge


def answer(person: Person, challenge: str, code: str) -> SignedIn:
    """Finish a sign-in."""
    body: Json = {"challenge": challenge, "code": code}
    signed = person.send("POST", "/auth/login/code", body, SignedIn)
    if signed.tokens is None:
        me = person.get("/auth/me", Me)
        person.csrf, person.id = me.csrf_token, me.id
    return signed


def refused(person: Person, challenge: str, code: str, status: int = 401) -> str:
    """Expect a refusal and return its code."""
    body: Json = {"challenge": challenge, "code": code}
    return person.refused("POST", "/auth/login/code", body, status)


def count(town: Town, table: type[Base]) -> int:
    """Count the rows of a table."""
    with town.app.sessions() as db:
        return db.scalar(select(func.count()).select_from(table)) or 0
