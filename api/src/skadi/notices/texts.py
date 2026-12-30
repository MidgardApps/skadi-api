"""What each notice says. No text holds personal data, also not the name of a field."""

TEXTS = {
    "race_selected": "{race} está no calendário da equipa. Já te podes inscrever.",
    "approved": "A tua inscrição em {race} foi aprovada pela equipa.",
    "enrolled": "A equipa já te inscreveu em {race}.",
    "confirmed": "A tua inscrição em {race} está confirmada.",
    "cancelled": "A tua inscrição em {race} foi cancelada.",
    "data_requested": "A equipa precisa dos teus dados para te inscrever em {race}.",
    "share_again": "A chave da equipa mudou. Volta a partilhar os teus dados para {race}.",
    "deadline": "O prazo da equipa para {race} está a terminar.",
    "price_rise": "O preço de {race} sobe em breve.",
    "date_changed": "{race} tem uma nova data.",
    "status_changed": "O estado de {race} mudou.",
    "results_published": "Já há resultados de {race}.",
    "review_due": "Como foi {race}? Diz à equipa se voltavas.",
    "result_match": "Encontrámos um resultado teu em {race}. Confirma se está certo.",
    "result_added": "O teu resultado em {race} já está na app.",
    "results_unread": "Não conseguimos ler os resultados de {race}. Importa o ficheiro.",
    "gpx_added": "Já há percurso GPX de {race}.",
    "guia_added": "Já há guia do atleta de {race}.",
    "regulamento_added": "Já há regulamento de {race}.",
    "race_merged": "{race} foi juntada a outra corrida igual do calendário.",
    "refund_requested": "Há um pedido de reembolso de {race}.",
    "refund_approved": "O teu reembolso de {race} foi aprovado.",
    "refund_paid": "A equipa pagou o teu reembolso de {race}.",
    "refund_refused": "O teu reembolso de {race} foi recusado. Vê porquê na app.",
    "refund_again": "Volta a enviar os dados do reembolso de {race}.",
    "price_tier_updated": "Os preços de {race} mudaram.",
}

# Worth a mail. The others wait in the app.
MAILED = frozenset(
    {
        *("race_selected", "approved", "enrolled", "confirmed", "cancelled"),
        *("refund_requested", "refund_paid", "refund_refused", "refund_again"),
        *("data_requested", "share_again", "deadline", "price_rise"),
        *("date_changed", "status_changed", "race_merged"),
    }
)
