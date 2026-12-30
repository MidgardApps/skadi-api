"""A mail for each sign-in on a browser that the account does not know."""

from factors import count, same_address
from kit import Town
from new_device import news
from people import Json
from skadi.auth.models import KnownDevice


def test_only_a_new_browser_is_told(town: Town) -> None:
    """Not the first one, and not a known one after signing out."""
    ana = town.person("Ana")
    ana.call("POST", "/auth/logout", None, 204)
    ana.sign_in()
    assert news(town) == []
    other = same_address(town, ana)
    other.sign_in()
    (text,) = news(town)
    assert "em 10/01/2027 às 12:00 (UTC)" in text
    assert town.world.mails[-1].to == ana.email
    other.sign_in()
    assert len(news(town)) == 1


def test_the_cookie_says_nothing_and_no_script_reads_it(town: Town) -> None:
    """It is of no use for signing in."""
    ana = town.person("Ana")
    other = same_address(town, ana)
    body: Json = {"email": ana.email, "password": "uma palavra comprida"}
    headers = other.call("POST", "/auth/login", body).headers.get_list("set-cookie")
    (cookie,) = [one for one in headers if one.startswith("__Host-skadi-device=")]
    for part in ("HttpOnly", "Secure", "SameSite=strict", "Path=/", "Max-Age=34560000"):
        assert part in cookie


def test_one_browser_of_two_people(town: Town) -> None:
    """Each account has to know it on its own, and it keeps its cookie."""
    ana, rui = town.person("Ana"), town.person("Rui")
    ana.call("POST", "/auth/logout", None, 204)
    ana.email = rui.email
    ana.sign_in()
    assert len(news(town)) == 1
    ana.sign_in()
    assert len(news(town)) == 1
    assert count(town, KnownDevice) == 3


def test_a_browser_is_forgotten_after_400_days(town: Town) -> None:
    """Each sign-in starts the time again."""
    ana = town.person("Ana")
    town.pass_time(days=399)
    ana.sign_in()
    town.pass_time(days=399)
    town.work()
    assert count(town, KnownDevice) == 1
    town.pass_time(days=1)
    town.work()
    assert count(town, KnownDevice) == 0
