"""The text that a member accepts before a team sees their name and photo."""

from pydantic import BaseModel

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


class Consent(BaseModel):
    """The text to show, with the number to send back."""

    version: int
    text: str


def current() -> Consent:
    """Return the text of today."""
    return Consent(version=CURRENT, text=TEXTS[CURRENT])
