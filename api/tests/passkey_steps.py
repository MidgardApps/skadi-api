"""What somebody with a passkey does on the account page and at the sign-in."""

from authenticator import Authenticator
from kit import Town
from people import PHRASE, Json, Person
from skadi.auth.passkey_schemas import PasskeyOptions, PasskeySetup
from skadi.auth.schemas import FactorView, RecoveryCodes, SignedIn


def add(person: Person, key: Authenticator, **proof: str | dict[str, str]) -> list[str]:
    """Add a passkey, and return the recovery codes of the first method."""
    body: Json = {"password": PHRASE, **proof}
    options = person.send("POST", "/auth/factor/passkeys/setup", body, PasskeySetup)
    made: Json = {**key.make(options)}
    return person.send("POST", "/auth/factor/passkeys", made, RecoveryCodes, 201).codes


def confirm(person: Person, key: Authenticator) -> Json:
    """Return the password and a fresh proof of a passkey."""
    options = person.send("POST", "/auth/factor/proof", {}, PasskeyOptions)
    return {"password": PHRASE, "passkey": key.sign(options)}


def options_for(person: Person, challenge: str) -> PasskeyOptions:
    """Ask for the options of a sign-in."""
    body: Json = {"challenge": challenge}
    return person.send("POST", "/auth/login/passkey/options", body, PasskeyOptions)


def sign_in(person: Person, challenge: str, key: Authenticator) -> SignedIn:
    """Finish a sign-in with a passkey."""
    body: Json = {"challenge": challenge, "passkey": key.sign(options_for(person, challenge))}
    return person.send("POST", "/auth/login/passkey", body, SignedIn)


def methods_of(person: Person) -> tuple[bool, bool, list[str], int]:
    """Return what the account page shows."""
    seen = person.get("/auth/factor", FactorView)
    return seen.on, seen.app, [row.name for row in seen.passkeys], seen.recovery_codes_left


def last_mail(town: Town) -> str:
    """Deliver the mails and return the newest subject."""
    town.work()
    return town.world.mails[-1].subject


def not_accepted(person: Person, challenge: str, proof: dict[str, str]) -> str:
    """Expect the refusal of a sign-in."""
    body: Json = {"challenge": challenge, "passkey": proof}
    return person.refused("POST", "/auth/login/passkey", body, 401)
