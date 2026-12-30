"""Write and deliver the mails about accounts and teams."""

import re
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy.orm import Session

from skadi.auth.models import AuthSession, MailToken, User
from skadi.catalog.models import Race
from skadi.deps import Context
from skadi.jobs.queue import enqueue
from skadi.mail import Mail
from skadi.notices.models import Notice
from skadi.notices.texts import TEXTS
from skadi.teams.models import Invitation, Section, Team
from skadi.tokens import link_token

_VERIFY = """Olá!

Confirma o teu endereço para entrares na Skadi:

{link}

A ligação é válida durante 48 horas. Se não criaste esta conta, ignora este e-mail.
"""
_RESET = """Olá!

Alguém pediu uma nova palavra-passe para a tua conta. Para a escolheres, abre:

{link}

A ligação é válida durante 1 hora. Se não foste tu, ignora este e-mail.
Isto não altera a palavra-passe do teu cofre. Essa ninguém a pode repor.
"""
_EXISTS = """Olá!

Alguém tentou criar uma conta com este endereço, mas ela já existe. Podes entrar aqui:

{link}

Se te esqueceste da palavra-passe, pede uma nova nessa página.
"""
_INVITE = """Olá!

Tens um convite para {place} na Skadi. Para aceitares, abre:

{link}

A ligação é válida durante 14 dias. Se não conheces esta equipa, ignora este e-mail.
"""
# What happened to the account, for its owner. Somebody who did not do it can still react.
_ACCOUNT = """Olá!

{text}

Se foste tu, não tens de fazer nada. Se não foste tu, escolhe já uma nova palavra-passe em
{link} e fala com quem gere a Skadi.
"""
_EVENTS = {
    "factor_on": (
        "Segundo fator ligado",
        "O segundo fator da tua conta está ligado. As outras sessões terminaram.",
    ),
    "factor_off": (
        "Segundo fator desligado",
        "O segundo fator da tua conta foi desligado. Para entrar basta a palavra-passe.",
    ),
    "factor_changed": (
        "Segundo fator alterado",
        "Foi ligada ou retirada uma forma de confirmar a entrada na tua conta.",
    ),
    "factor_reset": (
        "Segundo fator retirado",
        "Quem gere a Skadi retirou o segundo fator da tua conta e terminou todas as sessões.",
    ),
    "recovery_used": (
        "Código de recuperação usado",
        "Alguém usou um código de recuperação da tua conta. Esse código já não funciona.",
    ),
    "password_changed": (
        "Palavra-passe alterada",
        "A palavra-passe da tua conta foi alterada.",
    ),
}
_UNSAFE = re.compile(r"[^\w ()]+")
_LONGEST_DEVICE = 40
_NEW_DEVICE = "Alguém entrou na tua conta num dispositivo novo: {device}, em {day} às {time} (UTC)."


_NOTICE = """Olá!

{text}

Vê os detalhes em {link}
"""


def queue_token_mail(db: Session, now: datetime, token: MailToken) -> None:
    """Queue the mail of a verification or a password reset."""
    enqueue(db, now, "mail", {"about": token.purpose, "id": str(token.id)})


def queue_mail(db: Session, now: datetime, about: str, row_id: UUID) -> None:
    """Queue the mail about an invitation or an account."""
    enqueue(db, now, "mail", {"about": about, "id": str(row_id)})


def deliver(app: Context, db: Session, payload: dict[str, str]) -> None:
    """Send one queued mail. A row that is gone means there is nothing left to say."""
    mail = _write(app, db, payload["about"], UUID(payload["id"]))
    if mail is not None:
        app.send_mail(mail)


def _write(app: Context, db: Session, about: str, row_id: UUID) -> Mail | None:
    """Build the mail about one row."""
    if about in _EVENTS:
        return _event(app, db, about, row_id)
    builders = {
        "invite": _invitation,
        "exists": _existing,
        "notice": _notice,
        "new_device": _new_device,
    }
    return builders.get(about, _token)(app, db, row_id)


def _token(app: Context, db: Session, row_id: UUID) -> Mail | None:
    """Build the mail with a link that works once."""
    token = db.get(MailToken, row_id)
    user = db.get(User, token.user_id) if token else None
    if token is None or user is None or token.expires_at <= app.now():
        return None
    page, subject, text = {
        "verify": ("confirmar", "Confirma o teu endereço", _VERIFY),
        "reset": ("nova-palavra-passe", "Nova palavra-passe", _RESET),
    }[token.purpose]
    return Mail(user.email, subject, text.format(link=_link(app, page, token.purpose, token.id)))


def _existing(app: Context, db: Session, row_id: UUID) -> Mail | None:
    """Build the mail for somebody who signed up twice."""
    user = db.get(User, row_id)
    if user is None:
        return None
    text = _EXISTS.format(link=f"{app.settings.public_url}/entrar")
    return Mail(user.email, "Já tens uma conta na Skadi", text)


def _event(app: Context, db: Session, about: str, row_id: UUID) -> Mail | None:
    """Build the mail about a change of the account."""
    user = db.get(User, row_id)
    if user is None:
        return None
    subject, text = _EVENTS[about]
    link = f"{app.settings.public_url}/entrar"
    return Mail(user.email, subject, _ACCOUNT.format(text=text, link=link))


def _new_device(app: Context, db: Session, row_id: UUID) -> Mail | None:
    """Build the mail about a sign-in. One that has ended already is not worth a mail."""
    session = db.get(AuthSession, row_id)
    user = db.get(User, session.user_id) if session else None
    if session is None or user is None:
        return None
    at = session.created_at.astimezone(UTC)
    # Whoever signed in chose this text, so it cannot bring an address into the mail.
    device = _UNSAFE.sub(" ", session.device)[:_LONGEST_DEVICE].strip() or "sem nome"
    text = _NEW_DEVICE.format(device=device, day=f"{at:%d/%m/%Y}", time=f"{at:%H:%M}")
    link = f"{app.settings.public_url}/entrar"
    return Mail(user.email, "Novo início de sessão", _ACCOUNT.format(text=text, link=link))


def _invitation(app: Context, db: Session, row_id: UUID) -> Mail | None:
    """Build the mail of an invitation."""
    invitation = db.get(Invitation, row_id)
    team = db.get(Team, invitation.team_id) if invitation else None
    if invitation is None or team is None:
        return None
    link = _link(app, "convite", "invite", invitation.id)
    name = " ".join(team.name.split())
    section = db.get(Section, invitation.section_id) if invitation.section_id else None
    place = f"a equipa {name}"
    if section is not None:
        place = f"a secção {' '.join(section.name.split())} da equipa {name}"
    return Mail(invitation.email, f"Convite para {name}", _INVITE.format(place=place, link=link))


def _notice(app: Context, db: Session, row_id: UUID) -> Mail | None:
    """Build the mail of a notice."""
    notice = db.get(Notice, row_id)
    if notice is None:
        return None
    user = db.get_one(User, notice.user_id)
    text = TEXTS[notice.kind].format(race=db.get_one(Race, notice.race_id).facts.name)
    link = f"{app.settings.public_url}/equipas/{notice.team_id}/provas/{notice.race_id}"
    return Mail(user.email, "Novidades da tua equipa", _NOTICE.format(text=text, link=link))


def _link(app: Context, page: str, purpose: str, row_id: UUID) -> str:
    """Return the address of a page. The fragment never reaches a server or its logs."""
    return f"{app.settings.public_url}/{page}#{link_token(app.settings, purpose, row_id)}"
