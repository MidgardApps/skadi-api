"""Turn the second factor on and off."""

from factors import Phone, answer, ask, begin, count, turn_on
from kit import Town
from people import PHRASE, Json
from skadi.auth import console
from skadi.auth.models import LoginChallenge, RecoveryCode, SecondFactor
from skadi.auth.schemas import FactorView, RecoveryCodes


def _subjects(town: Town) -> list[str]:
    """Deliver the mails and return their subjects."""
    town.work()
    return [mail.subject for mail in town.world.mails]


def test_the_first_code_turns_it_on(town: Town) -> None:
    """The other sessions end, and ten different recovery codes come once."""
    ana = town.person("Ana")
    other = town.visitor()
    other.email = ana.email
    other.sign_in()
    assert ana.get("/auth/factor", FactorView) == FactorView(on=False, recovery_codes_left=0)
    phone = turn_on(town, ana)
    assert len(set(phone.paper)) == 10
    assert all(len(code) == 19 for code in phone.paper)
    assert ana.get("/auth/factor", FactorView) == FactorView(on=True, recovery_codes_left=10)
    assert other.refused("GET", "/auth/me", status=401) == "unauthenticated"
    assert _subjects(town)[-1] == "Segundo fator ligado"


def test_the_setup_needs_the_password_and_the_right_code(town: Town) -> None:
    """A stolen session alone cannot turn it on, and a wrong code changes nothing."""
    ana = town.person("Ana")
    wrong: Json = {"password": "another password"}
    assert ana.refused("POST", "/auth/factor/setup", wrong) == "wrong_password"
    assert ana.refused("POST", "/auth/factor/confirm", {"code": "123456"}, 409) == "no_setup"
    phone = Phone(town, begin(ana), [])
    late: Json = {"code": phone.code(-2)}
    assert ana.refused("POST", "/auth/factor/confirm", late) == "wrong_code"
    assert not ana.get("/auth/factor", FactorView).on
    ana.call("POST", "/auth/factor/confirm", {"code": phone.code()})


def test_a_second_start_replaces_the_first(town: Town) -> None:
    """Only the newest picture counts, for one hour, and never over a factor that is on."""
    ana = town.person("Ana")
    old, new = Phone(town, begin(ana), []), Phone(town, begin(ana), [])
    assert ana.refused("POST", "/auth/factor/confirm", {"code": old.code()}) == "wrong_code"
    town.pass_time(hours=1)
    assert ana.refused("POST", "/auth/factor/confirm", {"code": new.code()}, 409) == "no_setup"
    turn_on(town, ana)
    again: Json = {"password": PHRASE}
    assert ana.refused("POST", "/auth/factor/setup", again, 409) == "factor_exists"
    assert ana.refused("POST", "/auth/factor/confirm", {"code": "123456"}, 409) == "no_setup"


def test_an_unfinished_setup_is_deleted(town: Town) -> None:
    """The cleaning job leaves a finished one alone."""
    ana, rui = town.person("Ana"), town.person("Rui")
    begin(ana)
    turn_on(town, rui)
    town.pass_time(hours=2)
    town.work()
    assert count(town, SecondFactor) == 1


def test_turning_it_off_needs_the_password_and_a_code(town: Town) -> None:
    """After that the password is enough again."""
    ana = town.person("Ana")
    phone = turn_on(town, ana)
    assert ana.refused("POST", "/auth/factor/off", {"password": PHRASE}) == "code_needed"
    wrong: Json = {"password": PHRASE, "code": "000000"}
    assert ana.refused("POST", "/auth/factor/off", wrong) == "wrong_code"
    guess: Json = {"password": "another password", "code": phone.fresh()}
    assert ana.refused("POST", "/auth/factor/off", guess) == "wrong_password"
    ana.call("POST", "/auth/factor/off", {"password": PHRASE, "code": phone.code()}, 204)
    assert ana.get("/auth/factor", FactorView) == FactorView(on=False, recovery_codes_left=0)
    ana.sign_in()
    assert _subjects(town)[-1] == "Segundo fator desligado"
    # Without a factor there is nothing to turn off, and nobody gets a mail about it.
    town.pass_time(minutes=15)
    ana.call("POST", "/auth/factor/off", {"password": PHRASE}, 204)
    assert _subjects(town)[-1] == "Segundo fator desligado"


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


def test_the_operator_removes_a_factor(town: Town) -> None:
    """Every session ends, the password works alone, and the owner gets a mail."""
    ana = town.person("Ana")
    assert "no second factor" in console.run(town.app, ["reset-factor", ana.email])
    turn_on(town, ana)
    assert "is gone" in console.run(town.app, ["reset-factor", " ANA@example.org"])
    assert ana.refused("GET", "/auth/me", status=401) == "unauthenticated"
    ana.sign_in()
    assert _subjects(town)[-1] == "Segundo fator retirado"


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
