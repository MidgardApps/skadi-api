"""An app admin with a second factor."""

from dataclasses import dataclass

from pydantic import TypeAdapter

from factors import Phone, answer, ask, turn_on
from kit import Town
from people import PHRASE, Json, Person
from skadi.admin.account_list import AccountPage, AccountView
from skadi.admin.state_routes import ActionView
from skadi.auth import console

ACTIONS = TypeAdapter(list[ActionView])


@dataclass
class Keeper:
    """Somebody who runs the app."""

    town: Town
    person: Person
    phone: Phone

    def proof(self, **more: str | int | bool | None) -> Json:
        """Return the password and a code that nobody used, with the rest of a request."""
        # A minute between two actions, so the limit on passwords does not count them together.
        self.town.pass_time(minutes=16)
        return {"password": PHRASE, "code": self.phone.fresh(), **more}

    def accounts(self, search: str = "") -> list[AccountView]:
        """List accounts."""
        return self.person.get(f"/admin/accounts?q={search}", AccountPage).accounts

    def find(self, person: Person) -> AccountView:
        """Return the account of somebody."""
        (found,) = [one for one in self.accounts() if one.email == person.email]
        return found


def keeper(town: Town, name: str = "Nora") -> Keeper:
    """Make somebody run the app, and sign in with a code."""
    person = town.person(name)
    phone = turn_on(town, person)
    console.run(town.app, ["make-admin", person.email])
    answer(person, ask(person), phone.fresh())
    return Keeper(town, person, phone)
