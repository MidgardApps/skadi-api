"""Commands of the operator for accounts. Registration is closed on a public server.

python -m skadi.auth.console invite ana@example.org
python -m skadi.auth.console invite ana@example.org Ana
python -m skadi.auth.console allow-teams ana@example.org
python -m skadi.auth.console deny-teams ana@example.org
python -m skadi.auth.console disable ana@example.org
python -m skadi.auth.console enable ana@example.org
python -m skadi.auth.console make-admin ana@example.org
python -m skadi.auth.console remove-admin ana@example.org
python -m skadi.auth.console reset-factor ana@example.org
"""

import secrets
import sys

from pydantic import ValidationError
from sqlalchemy.orm import Session

from skadi.admin import people
from skadi.admin.access import note
from skadi.auth import accounts, factor
from skadi.auth.models import User
from skadi.auth.schemas import Registration
from skadi.auth.sessions import close_all
from skadi.config import load_settings, validate_settings
from skadi.deps import Context, make_context

_USAGE = (
    "usage: python -m skadi.auth.console "
    "invite EMAIL [NAME] | allow-teams EMAIL | deny-teams EMAIL | "
    "disable EMAIL | enable EMAIL | make-admin EMAIL | remove-admin EMAIL | reset-factor EMAIL"
)


def invite(app: Context, email: str, alias: str | None = None) -> str:
    """Store an account and queue the mail with its link."""
    asked = Registration(email=email, alias=alias, password=secrets.token_urlsafe(24))
    with app.sessions() as db:
        people.invite(app, db, None, asked.email, asked.alias)
        db.commit()
    return "The worker sends the link in a moment. It works for 48 hours."


def _find(db: Session, email: str) -> User:
    """Return the account of an address, or stop the command."""
    user = accounts.find_user(db, email.strip().lower())
    if user is None:
        raise SystemExit("no account has this address")
    return user


def reset_factor(app: Context, email: str) -> str:
    """Remove the second factor of somebody who lost the phone, and end every session.

    Talk to the person first, by a way that is not their mail.
    """
    with app.sessions() as db:
        user = _find(db, email)
        if not factor.is_on(db, user.id):
            return "This account has no second factor."
        factor.turn_off(app, db, user.id, "factor_reset")
        note(app, db, None, "factor_reset", user.id)
        close_all(db, user)
        db.commit()
    return "The second factor is gone. The account signs in with its password, and gets a mail."


def allow(app: Context, email: str, allowed: bool) -> str:
    """Disable an account and end its sessions, or enable it again."""
    with app.sessions() as db:
        change = people.unblock if allowed else people.block
        change(app, db, None, _find(db, email))
        db.commit()
    return "The account works again." if allowed else "The account is disabled and signed out."


def allow_teams(app: Context, email: str, allowed: bool) -> str:
    """Let somebody create teams, or take it back. The teams that exist stay."""
    with app.sessions() as db:
        people.allow_teams(app, db, None, _find(db, email), allowed)
        db.commit()
    return "The account may create teams." if allowed else "The account may not create teams."


def make_admin(app: Context, email: str, allowed: bool) -> str:
    """Let somebody run the app, or take it back. Only this command does it."""
    with app.sessions() as db:
        user = _find(db, email)
        user.app_admin = allowed
        note(app, db, None, "admin_given" if allowed else "admin_taken", user.id)
        db.commit()
        ready = factor.is_on(db, user.id)
    if not allowed:
        return "The account does not run the app any more."
    if ready:
        return "The account runs the app. It signs in again to see the pages."
    return "The account runs the app once it has a second factor."


def run(app: Context, words: list[str]) -> str:
    """Run one command and return what to print."""
    match words:
        case ["invite", email]:
            return invite(app, email)
        case ["invite", email, alias]:
            return invite(app, email, alias)
        case ["disable" | "enable" as command, email]:
            return allow(app, email, command == "enable")
        case ["allow-teams" | "deny-teams" as command, email]:
            return allow_teams(app, email, command == "allow-teams")
        case ["make-admin" | "remove-admin" as command, email]:
            return make_admin(app, email, command == "make-admin")
        case ["reset-factor", email]:
            return reset_factor(app, email)
        case _:
            raise SystemExit(_USAGE)


def main() -> None:
    """Run the command of the command line."""
    settings = load_settings()
    validate_settings(settings)
    try:
        said = run(make_context(settings), sys.argv[1:])
    except ValidationError as error:
        fields = ", ".join(str(item["loc"][0]) for item in error.errors())
        raise SystemExit(f"not valid: {fields}") from None
    sys.stdout.write(f"{said}\n")


if __name__ == "__main__":
    main()
