"""What an app admin sees of invitations, and what is written down."""

from pydantic import TypeAdapter

from admins import ACTIONS, keeper
from kit import Town
from people import PHRASE, Json
from skadi.admin.invitation_list import AnyInvitation
from skadi.auth import console
from skadi.auth.schemas import Me

INVITATIONS = TypeAdapter(list[AnyInvitation])


def test_the_invitations_of_every_team_show_their_state(town: Town) -> None:
    """Only the name of the team, the role, and what became of the mail."""
    admin, ana, eva = keeper(town), town.person("Ana"), town.person("Eva")
    first, second = town.team(ana), town.team(eva)
    ana.call("POST", f"{first}/invitations", {"email": "rui@example.org"}, 201)
    town.world.mail_works = False
    body: Json = {"email": "zoe@example.org", "role": "admin"}
    eva.call("POST", f"{second}/invitations", body, 201)
    town.work()
    found = INVITATIONS.validate_json(admin.person.call("GET", "/admin/invitations").content)
    states = {one.email: (one.team, one.role, one.state) for one in found}
    assert states == {
        "rui@example.org": ("Lobos da Serra", "athlete", "sending"),
        "zoe@example.org": ("Lobos da Serra", "admin", "sending"),
    }
    town.pass_time(days=15)
    # The session ended meanwhile.
    admin.person.call("GET", "/admin/invitations", None, 401)


def test_every_change_is_written_down(town: Town) -> None:
    """With who did it. A command on the server has no name, and a deleted account leaves none."""
    admin, ana = keeper(town), town.person("Ana")
    path = f"/admin/accounts/{ana.id}"
    admin.person.call("POST", f"{path}/block", admin.proof(), 204)
    admin.person.call("POST", f"{path}/unblock", admin.proof(), 204)
    town.pass_time(minutes=1)
    console.run(town.app, ["deny-teams", ana.email])
    seen = ACTIONS.validate_json(admin.person.call("GET", "/admin/actions").content)
    assert [(one.action, one.admin, one.user) for one in seen] == [
        ("teams_denied", None, "Ana"),
        ("unblocked", "Nora", "Ana"),
        ("blocked", "Nora", "Ana"),
        ("admin_given", None, "Nora"),
    ]
    ana.sign_in()
    assert ana.get("/auth/me", Me).id == ana.id
    ana.call("POST", "/auth/me/delete", {"password": PHRASE}, 204)
    seen = ACTIONS.validate_json(admin.person.call("GET", "/admin/actions").content)
    assert [one.user for one in seen] == [None, None, None, "Nora"]
