"""The texts that a member accepts before a team sees their name and photo, or their address."""

from pydantic import BaseModel

from skadi.errors import ApiError

# Add a text with a new number when the meaning changes. The row of a member keeps the number, so an
# old text stays here while a row can name it.
TEXTS = {
    1: (
        "O teu nome e a tua fotografia ficam visíveis para todos os membros desta equipa, e só "
        "para eles. Ao contrário dos dados do cofre, o servidor consegue ler estes dois dados. "
        "Só servem para a equipa te reconhecer. A tua participação na equipa não depende disto. "
        "Podes retirar ou mudar os dois em qualquer altura: são apagados logo, e desaparecem "
        "das cópias de segurança quando estas expiram."
    )
}
CURRENT = max(TEXTS)
ADDRESS_TEXTS = {
    1: (
        "Os administradores desta equipa, e só eles, passam a ver o teu endereço de e-mail. Sem "
        "isso, veem o teu nome na aplicação, ou um número se não escolheste nome. A tua "
        "participação na equipa não depende disto. Podes voltar a esconder o endereço em qualquer "
        "altura."
    )
}
ADDRESS_CURRENT = max(ADDRESS_TEXTS)


def require(accepted: int, current_version: int) -> None:
    """Refuse a consent to an older text."""
    if accepted != current_version:
        raise ApiError(409, "consent_changed", "O texto mudou. Lê-o outra vez antes de aceitares.")


class Consent(BaseModel):
    """The text to show, with the number to send back."""

    version: int
    text: str


def current() -> Consent:
    """Return the text of today."""
    return Consent(version=CURRENT, text=TEXTS[CURRENT])


def current_address() -> Consent:
    """Return the text of today about the address."""
    return Consent(version=ADDRESS_CURRENT, text=ADDRESS_TEXTS[ADDRESS_CURRENT])
