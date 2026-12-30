"""The recovery codes, and the key that the server encrypts."""

from dataclasses import replace

from pydantic import SecretStr
from sqlalchemy.orm import Session

from factors import answer, ask, refused, turn_on
from kit import Town
from people import PHRASE, Json, Person
from skadi.auth import factor, factor_keys
from skadi.auth.passkey_schemas import Proof
from skadi.auth.schemas import FactorView, RecoveryCodes
from skadi.deps import Context


def _proves(app: Context, db: Session, person: Person, code: str) -> bool:
    """Tell whether a code is right for somebody who is signed in."""
    return factor.prove(app, db, person.id, Proof(code=code), "confirm")


def test_new_recovery_codes_replace_the_old_ones(town: Town) -> None:
    """They need a code too, and an account without a factor gets none."""
    ana = town.person("Ana")
    alone: Json = {"password": PHRASE}
    assert ana.refused("POST", "/auth/factor/recovery-codes", alone) == "wrong_code"
    phone = turn_on(town, ana)
    body: Json = {"password": PHRASE, "code": phone.fresh()}
    new = ana.send("POST", "/auth/factor/recovery-codes", body, RecoveryCodes).codes
    assert not set(new) & set(phone.paper)
    challenge = ask(ana)
    old: Json = {"challenge": challenge, "code": phone.paper[0]}
    assert ana.refused("POST", "/auth/login/code", old, 401) == "wrong_code"
    answer(ana, challenge, new[0])


def test_a_recovery_code_works_once(town: Town) -> None:
    """In any way of writing it, and the owner gets a mail."""
    ana = town.person("Ana")
    phone = turn_on(town, ana)
    answer(ana, ask(ana), f" {phone.paper[0].lower().replace('-', ' ')} ")
    assert refused(ana, ask(ana), phone.paper[0]) == "wrong_code"
    assert ana.get("/auth/factor", FactorView).recovery_codes_left == 9
    town.work()
    assert "Código de recuperação usado" in [mail.subject for mail in town.world.mails]


def test_a_recovery_code_needs_no_setting(town: Town) -> None:
    """So a lost `AUDIT_SECRET` locks nobody out who kept the paper."""
    ana = town.person("Ana")
    phone = turn_on(town, ana)
    other = town.app.settings.model_copy(update={"audit_secret": SecretStr("x" * 32)})
    with town.app.sessions() as db:
        assert _proves(replace(town.app, settings=other), db, ana, phone.paper[3])


def test_a_change_of_the_audit_secret_keeps_the_factor(town: Town) -> None:
    """The hourly job encrypts the key again, and then the old secret is not needed."""
    ana = town.person("Ana")
    phone = turn_on(town, ana)
    old, new = town.app.settings.audit_secret, SecretStr("n" * 32)
    both = town.app.settings.model_copy(update={"audit_secret": new, "audit_secret_previous": old})
    only = both.model_copy(update={"audit_secret_previous": SecretStr("")})
    with town.app.sessions() as db:
        assert not _proves(replace(town.app, settings=only), db, ana, phone.fresh())
        db.rollback()
        factor_keys.change_keys(replace(town.app, settings=only), db, {})
        factor_keys.change_keys(replace(town.app, settings=both), db, {})
        assert _proves(replace(town.app, settings=only), db, ana, phone.code())
        db.commit()
        # Between the change and the job, a sign-in works too.
        assert _proves(replace(town.app, settings=both), db, ana, phone.fresh())


def test_no_secret_is_readable_in_the_database_or_the_mails(town: Town) -> None:
    """Neither the key of the app nor a recovery code."""
    ana = town.person("Ana")
    phone = turn_on(town, ana)
    with town.app.sessions() as db:
        sealed = db.connection().exec_driver_sql("SELECT sealed FROM second_factors").scalar_one()
        hashes = db.connection().exec_driver_sql("SELECT code_hash FROM recovery_codes").scalars()
        stored = b"".join([bytes(sealed), *(bytes(one) for one in hashes)])
    town.work()
    written = " ".join(mail.text for mail in town.world.mails).encode() + stored
    assert phone.secret not in written
    assert not [code for code in phone.paper if code.encode() in written]
    assert not [code for code in phone.paper if code.replace("-", "").encode() in written]
