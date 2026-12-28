"""The text that a member accepts before the first run is sent."""

from skadi.teams.consent import Consent

# The same rule as in `teams.consent`: a new meaning gets a new number, and old texts stay.
TEXTS = {
    1: (
        "Na liga, a equipa vê o teu nome na equipa, os teus totais e os teus melhores tempos. "
        "O ficheiro é lido no teu dispositivo e não sai de lá. De um treino enviamos só o dia, o "
        "piso, a distância, a subida, o tempo e os melhores tempos em 1, 5, 10, 21 e 42 km. De "
        "uma prova em que estás inscrito enviamos também o mapa do percurso, que a equipa pode "
        "ver. Os administradores da equipa veem cada corrida, para esconderem valores "
        "impossíveis. Entrar é opcional, e a tua participação na equipa não depende disto. Podes "
        "apagar uma corrida ou sair da liga em qualquer altura: o que enviaste é apagado logo, e "
        "desaparece das cópias de segurança quando estas expiram."
    )
}
CURRENT = max(TEXTS)


def current() -> Consent:
    """Return the text of today."""
    return Consent(version=CURRENT, text=TEXTS[CURRENT])
