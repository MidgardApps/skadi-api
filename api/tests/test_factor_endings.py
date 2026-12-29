"""What cannot be taken back asks for a code."""

from factors import count, turn_on
from kit import Town
from people import PHRASE, Json
from skadi.auth.models import LoginChallenge, RecoveryCode, SecondFactor


def test_the_owner_passes_the_team_on_with_a_code(town: Town) -> None:
    """The same for the end of the team. Without a factor nothing changes."""
    ana, rui = town.person("Ana"), town.person("Rui")
    team = town.team(ana, rui)
    ana.call("PUT", f"{team}/members/{rui.id}", {"role": "admin"}, 204)
    phone = turn_on(town, ana)
    heir: Json = {"user_id": str(rui.id)}
    assert ana.refused("PUT", f"{team}/owner", heir) == "wrong_password"
    assert ana.refused("PUT", f"{team}/owner", {**heir, "password": PHRASE}) == "code_needed"
    end: Json = {"password": PHRASE}
    assert ana.refused("POST", f"{team}/delete", end) == "code_needed"
    ana.call("PUT", f"{team}/owner", {**heir, "password": PHRASE, "code": phone.fresh()}, 204)
    rui.call("PUT", f"{team}/owner", {"user_id": str(ana.id)}, 204)
    town.pass_time(minutes=15)
    ana.call("POST", f"{team}/delete", {**end, "code": phone.fresh()}, 204)


def test_deleting_the_account_needs_a_code(town: Town) -> None:
    """The rows of the factor go with the account."""
    ana = town.person("Ana")
    phone = turn_on(town, ana)
    assert ana.refused("POST", "/auth/me/delete", {"password": PHRASE}) == "code_needed"
    ana.call("POST", "/auth/me/delete", {"password": PHRASE, "code": phone.fresh()}, 204)
    assert [count(town, table) for table in (SecondFactor, RecoveryCode, LoginChallenge)] == [
        0,
        0,
        0,
    ]
