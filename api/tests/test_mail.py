"""The mail server."""

import ssl

import pytest
from pydantic import SecretStr

from kit import Town
from skadi.config import Settings
from skadi.jobs.queue import enqueue
from skadi.mail import Mail, smtp_sender, to_message


def test_mail_about_a_deleted_row_is_dropped(town: Town) -> None:
    """The job ends, because there is nobody to write to."""
    missing = "00000000-0000-0000-0000-000000000000"
    with town.app.sessions() as db:
        for about in ("exists", "invite", "verify"):
            enqueue(db, town.world.now, "mail", {"about": about, "id": missing})
        db.commit()
    town.work()
    assert not town.world.mails


def _only_new_tls(context: ssl.SSLContext) -> None:
    """TLS 1.3 or nothing, and only with a certificate for the name of the server."""
    assert context.minimum_version is ssl.TLSVersion.TLSv1_3
    assert context.check_hostname
    assert context.verify_mode is ssl.CERT_REQUIRED


class _Server:
    """Stand-in for `smtplib.SMTP` that records the conversation."""

    said: list[str] = []

    def __init__(self, host: str, port: int, timeout: int) -> None:
        """Record the connection."""
        self.said.append(f"connect {host} {port} {timeout}")

    def __enter__(self) -> "_Server":
        """Open."""
        return self

    def __exit__(self, *_: object) -> None:
        """Close."""

    def starttls(self, context: ssl.SSLContext) -> None:
        """Record the encryption."""
        _only_new_tls(context)
        self.said.append("tls")

    def login(self, user: str, password: str) -> None:
        """Record the sign-in."""
        self.said.append(f"login {user} {password}")

    def send_message(self, message: object) -> None:
        """Record the message."""
        self.said.append(str(message))


@pytest.fixture(autouse=True)
def _quiet() -> None:
    """Forget the conversation of the test before, which can be this one: mutmut runs it twice."""
    _Server.said.clear()


def test_mail_goes_out_encrypted(monkeypatch: pytest.MonkeyPatch) -> None:
    """STARTTLS comes before the password."""
    monkeypatch.setattr("skadi.mail.smtplib.SMTP", _Server)
    settings = Settings(smtp_host="mail", smtp_user="u", smtp_password=SecretStr("p"))
    smtp_sender(settings)(Mail("ana@example.org", "Olá", "Texto"))
    smtp_sender(Settings(smtp_tls=False))(Mail("ana@example.org", "Olá", "Texto"))
    assert _Server.said[:3] == ["connect mail 1025 20", "tls", "login u p"]
    assert "To: ana@example.org" in _Server.said[3]
    assert len(_Server.said) == 6


def test_a_header_cannot_be_injected() -> None:
    """A line break in an address is refused."""
    with pytest.raises(ValueError, match="linefeed"):
        to_message(Mail("a@example.org\nBcc: b@example.org", "Olá", "Texto"), "s@example.org")


def test_port_465_is_encrypted_from_the_first_byte(monkeypatch: pytest.MonkeyPatch) -> None:
    """No STARTTLS follows, because the connection is already encrypted (RFC 8314)."""

    class _Encrypted(_Server):
        """Stand-in for `smtplib.SMTP_SSL`."""

        said: list[str] = []

        def __init__(self, host: str, port: int, timeout: int, context: ssl.SSLContext) -> None:
            """Record the connection and that it was encrypted."""
            super().__init__(host, port, timeout)
            _only_new_tls(context)

    monkeypatch.setattr("skadi.mail.smtplib.SMTP_SSL", _Encrypted)
    settings = Settings(
        smtp_host="mail", smtp_port=465, smtp_user="u", smtp_password=SecretStr("p")
    )
    smtp_sender(settings)(Mail("ana@example.org", "Olá", "Texto"))
    assert _Encrypted.said[:2] == ["connect mail 465 20", "login u p"]


def test_a_slash_after_the_public_address_does_not_double() -> None:
    """The paths of the links start with one."""
    assert Settings(public_url="https://example.org/").public_url == "https://example.org"
