"""What an app admin does with accounts and sees of invitations."""

from uuid import uuid4

from admins import keeper
from authenticator import Authenticator
from kit import Town
from passkey_steps import add
from people import PHRASE, Json
from skadi.admin.account_list import AccountPage


def test_accounts_are_found_by_address_and_name(town: Town) -> None:
    """A text with a sign of the search language is only a text."""
    admin = keeper(town)
    ana, rui = town.person("Ana"), town.person("Rui")
    assert [one.email for one in admin.accounts()] == [ana.email, admin.person.email, rui.email]
    assert [one.alias for one in admin.accounts("RUI")] == ["Rui"]
    assert [one.alias for one in admin.accounts(" ana@ ")] == ["Ana"]
    assert admin.accounts("%25") == []
    seen, own = admin.find(ana), admin.find(admin.person)
    shown = (seen.state, seen.second_factor, seen.app_admin, seen.last_seen_at is None)
    assert shown == ("active", False, False, False)
    assert (own.second_factor, own.app_admin) == (True, True)
    assert admin.person.get("/admin/accounts?q=rui", AccountPage).total == 1


def test_a_passkey_counts_as_a_second_factor(town: Town) -> None:
    """The list shows who has none."""
    admin, ana = keeper(town), town.person("Ana")
    add(ana, Authenticator())
    assert admin.find(ana).second_factor is True


def test_a_blocked_account_is_signed_out_at_once(town: Town) -> None:
    """Its team stays, and unblocking brings everything back."""
    admin, ana = keeper(town), town.person("Ana")
    team = town.team(ana)
    path = f"/admin/accounts/{ana.id}"
    admin.person.call("POST", f"{path}/block", admin.proof(), 204)
    assert ana.refused("GET", "/auth/me", status=401) == "unauthenticated"
    body: Json = {"email": ana.email, "password": PHRASE}
    assert ana.refused("POST", "/auth/login", body) == "disabled"
    assert admin.find(ana).state == "blocked"
    assert admin.person.refused("POST", f"{path}/password-link", None, 409) == "blocked"
    admin.person.call("POST", f"{path}/unblock", admin.proof(), 204)
    ana.sign_in()
    ana.call("GET", team)


def test_an_app_admin_is_changed_on_the_server_only(town: Town) -> None:
    """A stolen session of one cannot lock the others out."""
    admin, other = keeper(town), keeper(town, "Olga")
    for one in (admin.person, other.person):
        path = f"/admin/accounts/{one.id}/block"
        assert admin.person.refused("POST", path, admin.proof()) == "app_admin"
    missing = f"/admin/accounts/{uuid4()}/block"
    assert admin.person.refused("POST", missing, admin.proof(), 404) == "not_found"
