"""The mails about a sign-in on a new device."""

from kit import Town


def news(town: Town) -> list[str]:
    """Return the mails about a sign-in on a new device."""
    town.work()
    return [mail.text for mail in town.world.mails if mail.subject == "Novo início de sessão"]
