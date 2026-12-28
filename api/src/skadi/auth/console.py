"""Commands of the operator for accounts. Registration is closed on a public server.

python -m skadi.auth.console invite ana@example.org
python -m skadi.auth.console invite ana@example.org Ana
python -m skadi.auth.console disable ana@example.org
python -m skadi.auth.console enable ana@example.org
"""

import secrets
import sys

from pydantic import ValidationError

from skadi.auth import accounts
from skadi.auth.schemas import Registration
from skadi.auth.sessions import close_all
from skadi.config import load_settings, validate_settings
from skadi.deps import Context, make_context

_USAGE = "usage: python -m skadi.auth.console invite EMAIL [NAME] | disable EMAIL | enable EMAIL"


def invite(app: Context, email: str, alias: str | None = None) -> str:
    """Store an account and queue the mail with its link. Its owner chooses the password there."""
    asked = Registration(email=email, alias=alias, password=secrets.token_urlsafe(24))
    with app.sessions() as db:
        accounts.register(app, db, asked.email, asked.alias, asked.password)
        db.commit()
    return "The worker sends the link in a moment. It works for 48 hours."


def allow(app: Context, email: str, allowed: bool) -> str:
    """Disable an account and end its sessions, or enable it again."""
    with app.sessions() as db:
        user = accounts.find_user(db, email.strip().lower())
        if user is None:
            raise SystemExit("no account has this address")
        user.disabled_at = None if allowed else app.now()
        close_all(db, user)
        db.commit()
    return "The account works again." if allowed else "The account is disabled and signed out."


def run(app: Context, words: list[str]) -> str:
    """Run one command and return what to print."""
    match words:
        case ["invite", email]:
            return invite(app, email)
        case ["invite", email, alias]:
            return invite(app, email, alias)
        case ["disable" | "enable" as command, email]:
            return allow(app, email, command == "enable")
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
