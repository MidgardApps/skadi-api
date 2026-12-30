"""Plain-text mail in Portuguese. A mail names the action and a link, and no personal data."""

import smtplib
import ssl
from collections.abc import Callable
from dataclasses import dataclass
from email.message import EmailMessage

from skadi.config import Settings

_TIMEOUT = 20
# The port where a mail server expects TLS from the first byte (RFC 8314).
_IMPLICIT_TLS = 465


@dataclass(frozen=True)
class Mail:
    """One message."""

    to: str
    subject: str
    text: str


type Sender = Callable[[Mail], None]


def to_message(mail: Mail, sender: str) -> EmailMessage:
    """Build the message. `EmailMessage` refuses line breaks in headers."""
    message = EmailMessage()
    message["From"] = sender
    message["To"] = mail.to
    message["Subject"] = mail.subject
    message["Auto-Submitted"] = "auto-generated"
    message.set_content(mail.text)
    return message


def _tls() -> ssl.SSLContext:
    """Check the certificate, and accept only TLS 1.3."""
    context = ssl.create_default_context()
    context.minimum_version = ssl.TLSVersion.TLSv1_3
    return context


def _connect(settings: Settings) -> smtplib.SMTP:
    """Open a connection, with TLS from the first byte on the port that expects it."""
    host, port = settings.smtp_host, settings.smtp_port
    if settings.smtp_tls and port == _IMPLICIT_TLS:
        return smtplib.SMTP_SSL(host, port, timeout=_TIMEOUT, context=_tls())
    return smtplib.SMTP(host, port, timeout=_TIMEOUT)


def smtp_sender(settings: Settings) -> Sender:
    """Return a function that sends one mail through the configured server."""

    def send(mail: Mail) -> None:
        """Open a connection, sign in when configured, and send."""
        with _connect(settings) as server:
            if settings.smtp_tls and settings.smtp_port != _IMPLICIT_TLS:
                server.starttls(context=_tls())
            if settings.smtp_user:
                server.login(settings.smtp_user, settings.smtp_password.get_secret_value())
            server.send_message(to_message(mail, settings.mail_from))

    return send
