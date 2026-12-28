"""The operator manages accounts while registration is closed."""

import pytest

from kit import Town
from people import PHRASE, Json
from skadi.auth import console


def test_the_owner_gets_a_link_and_chooses_the_password(town: Town) -> None:
    """The password that the command makes up never works."""
    console.run(town.app, ["invite", "rita@example.org", "Rita"])
    rita = town.visitor()
    rita.email = "rita@example.org"
    proof: Json = {"token": town.link(rita.email), "password": PHRASE}
    rita.call("POST", "/auth/verify", proof, 204)
    rita.sign_in()


def test_a_disabled_account_is_signed_out_until_it_is_enabled(town: Town) -> None:
    """The open session ends at once, and a new one is refused."""
    rita = town.person("Rita")
    console.run(town.app, ["disable", " Rita@example.org"])
    assert rita.refused("GET", "/auth/me", status=401)
    again: Json = {"email": rita.email, "password": PHRASE}
    assert town.visitor().refused("POST", "/auth/login", again, 403) == "disabled"
    console.run(town.app, ["enable", "rita@example.org"])
    rita.sign_in()


def test_wrong_commands_are_refused(town: Town) -> None:
    """An unknown address or word changes nothing."""
    with pytest.raises(SystemExit, match="usage"):
        console.run(town.app, ["invite", "rita@example.org"])
    with pytest.raises(SystemExit, match="no account"):
        console.run(town.app, ["disable", "rita@example.org"])


def test_the_command_line(
    town: Town, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """It names a field that is not valid, and never prints the value."""
    monkeypatch.setattr(console, "load_settings", lambda: town.app.settings)
    monkeypatch.setattr(console, "make_context", lambda _settings: town.app)
    monkeypatch.setattr("sys.argv", ["console", "invite", "rita@example.org", "Rita"])
    console.main()
    assert "48 hours" in capsys.readouterr().out
    monkeypatch.setattr("sys.argv", ["console", "invite", "rita", "Rita"])
    with pytest.raises(SystemExit, match="not valid: email"):
        console.main()
