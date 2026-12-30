"""An invitation proves the address, also when somebody registered it before."""

from kit import Town
from people import PHRASE, Json
from skadi.auth.schemas import Me


def test_an_invitation_takes_over_an_unconfirmed_account(town: Town) -> None:
    """A stranger who registered the address first keeps nothing."""
    ana = town.person("Ana")
    team = town.team(ana)
    rui, stranger = town.visitor(), town.visitor()
    rui.email = stranger.email = "rui@example.org"
    squat: Json = {"email": rui.email, "alias": "Outro", "password": "uma frase do estranho"}
    stranger.call("POST", "/auth/register", squat, 202)
    town.work()
    ana.call("POST", f"{team}/invitations", {"email": rui.email}, 201)
    account: Json = {"token": town.link(rui.email), "alias": "Rui", "password": PHRASE}
    rui.call("POST", "/invitations/register", account, 204)
    login: Json = {"email": rui.email, "password": "uma frase do estranho"}
    assert stranger.refused("POST", "/auth/login", login, 401) == "invalid_credentials"
    rui.sign_in()
    assert rui.get("/auth/me", Me).alias == "Rui"
