"""What the mail about a new device says, and when there is none."""

from factors import same_address
from kit import Town
from new_device import news
from people import Json, phone_tokens
from skadi.auth.models import AuthSession


def test_a_phone_is_always_new(town: Town) -> None:
    """It has no cookie, and it signs in seldom."""
    ana = town.person("Ana")
    phone = same_address(town, ana)
    phone_tokens(phone)
    assert "Pixel" in news(town)[0]
    assert not [one for one in phone.http.cookies if one.startswith("__Host-skadi-device")]


def test_the_name_of_a_device_brings_no_address_into_the_mail(town: Town) -> None:
    """Whoever signs in chooses it."""
    ana = town.person("Ana")
    phone = same_address(town, ana)
    body: Json = {
        "email": ana.email,
        "password": "uma palavra comprida",
        "client": "mobile",
        "device": "http://mau.example/entrar " + "x" * 60,
    }
    phone.call("POST", "/auth/login", body)
    town.work()
    body["device"] = "://"
    phone.call("POST", "/auth/login", body)
    first, second = news(town)
    assert "http mau example entrar xxxxxxxxxxxxxxxx," in first
    assert "mau.example" not in first
    assert "sem nome" in second


def test_a_session_that_ended_gets_no_mail(town: Town) -> None:
    """The row is gone before the worker comes."""
    ana = town.person("Ana")
    same_address(town, ana).sign_in()
    with town.app.sessions() as db:
        db.query(AuthSession).delete()
        db.commit()
    assert news(town) == []
