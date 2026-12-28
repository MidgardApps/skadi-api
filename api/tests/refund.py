"""Steps that the tests of refunds share."""

from uuid import uuid4

from cryptography.hazmat.primitives.asymmetric import ec
from pydantic import TypeAdapter

import reference as ref
from people import Json, Person
from scene import Scene
from skadi.refunds.team_routes import OpenedDocument
from skadi.refunds.views import RefundView
from skadi.vault.key_routes import KeyView
from vaults import read_sealed, seal

VIEWS = TypeAdapter(list[RefundView])
ACCOUNT = {"holder": "Marca Pessoal Silva", "iban": "PT50000201231234567890154"}


def refund_context(*lines: str | int | list[str]) -> bytes:
    """Build the authenticated values of a document."""
    plain = [",".join(line) if isinstance(line, list) else line for line in lines]
    return ref.context("skadi/refund/1", *plain)


def document(scene: Scene, ident: str, amount: int) -> dict[str, object]:
    """Seal the account of the athlete to the team."""
    athlete = scene.athlete.person
    key = athlete.get(f"{scene.team}/key", KeyView)
    assert key.public_key is not None
    team_id, names = scene.team.removeprefix("/teams/"), sorted(ACCOUNT)
    bound = refund_context(team_id, key.version, str(athlete.id), ident, amount, names)
    sealed = seal(ref.unb64(key.public_key), ref.padded(ACCOUNT), bound)
    return {"team_key_version": key.version, "fields": names, "sealed": sealed}


def request(scene: Scene, amount: int = 1850, **change: object) -> dict[str, object]:
    """Return the body of a new request."""
    ident = str(uuid4())
    return {
        "id": ident,
        "team_id": scene.team.removeprefix("/teams/"),
        "race_id": scene.race.partition("/season/")[2],
        "athlete_id": str(scene.athlete.person.id),
        "amount_cents": amount,
        "document": document(scene, ident, amount),
        **change,
    }


def ask(scene: Scene, amount: int = 1850) -> str:
    """Approve the enrollment, ask for a refund, and return its path for the team."""
    accept(scene)
    reply = scene.athlete.person.post_json("/me/refunds", request(scene, amount), 201)
    return f"{scene.team}/refunds/{RefundView.model_validate_json(reply).id}"


def accept(scene: Scene) -> None:
    """Approve the enrollment of the athlete."""
    path = f"{scene.team}/enrollments/{scene.mine.id}"
    scene.admin.person.call("PATCH", path, {"status": "approved"})


def decide(scene: Scene, refund: str, state: str, reason: str | None = None) -> RefundView:
    """Move a request on."""
    body: Json = {"state": state} if reason is None else {"state": state, "reason": reason}
    return scene.admin.person.send("PUT", f"{refund}/state", body, RefundView)


def listed(person: Person, path: str) -> list[RefundView]:
    """Read a list of requests."""
    return VIEWS.validate_json(person.call("GET", path).content)


def opened(scene: Scene, refund: str, key: ec.EllipticCurvePrivateKey) -> bytes:
    """Fetch and decrypt a document, like the browser of an admin."""
    body = scene.admin.person.send("POST", f"{refund}/open", None, OpenedDocument)
    bound = refund_context(
        str(body.team_id),
        body.team_key_version,
        str(body.athlete_id),
        str(body.id),
        body.amount_cents,
        body.fields,
    )
    return ref.unseal(key, read_sealed(body.sealed), bound).rstrip()
