"""Лимиты тарифов: сколько разговоров и минут звонков входит в месяц, и цена сверх лимита.

Разговор — одна переписка клиента с ботом в любом текстовом канале (сайт, WhatsApp, Telegram, SMS).
Новый разговор начинается после завершения предыдущего или после 2 часов тишины.
Звонки считаются в минутах (по длительности звонка от Twilio).

Сверх лимита бот продолжает работать (бизнес не теряет клиентов), перерасход копится и
добавляется к следующему счёту. Защита от спама: при 3× лимите новые разговоры не начинаются.
"""
from __future__ import annotations

# conversations — разговоров в месяц, minutes — минут звонков в месяц (0 = звонки не входят в тариф)
LIMITS = {
    "EUR": {"basic": {"conversations": 200, "minutes": 0},
            "pro": {"conversations": 500, "minutes": 0},
            "voice": {"conversations": 1000, "minutes": 300}},
    "USD": {"basic": {"conversations": 300, "minutes": 0},
            "pro": {"conversations": 600, "minutes": 300},
            "voice": {"conversations": 1500, "minutes": 1000}},
}
OVERAGE = {"conversation": 0.15, "minute": 0.30}  # в валюте тарифа
HARD_CAP_FACTOR = 3  # при 3× лимите новые разговоры не начинаются (защита от спама)
WARN_LEVELS = (80, 100)  # предупреждения владельцу, % лимита


def limits_for(plan: str, currency: str) -> dict | None:
    """Лимиты тарифа. None — без лимита (пробный период и демо: их защищает дневной предел)."""
    table = LIMITS["USD" if currency == "USD" else "EUR"]
    return table.get(plan)


def overage_cost(plan: str, currency: str, conversations: int, minutes: int) -> tuple[int, int, float]:
    """(разговоров сверх, минут сверх, сумма) за месяц."""
    lim = limits_for(plan, currency)
    if not lim:
        return 0, 0, 0.0
    extra_c = max(0, conversations - lim["conversations"])
    extra_m = max(0, minutes - lim["minutes"]) if lim["minutes"] else 0
    return extra_c, extra_m, round(extra_c * OVERAGE["conversation"] + extra_m * OVERAGE["minute"], 2)


def money(amount: float, currency: str, lang: str = "en") -> str:
    sym = "$" if currency == "USD" else "€"
    s = f"{amount:.2f}" if amount != int(amount) else f"{int(amount)}"
    if currency != "USD" and lang != "en":
        s = s.replace(".", ",")
    return f"{sym}{s}"


def _num(n: int, lang: str) -> str:
    return f"{n:,}".replace(",", " " if lang not in ("en",) else ",")


# Подписи на 10 языках: {n} — разговоры, {m} — минуты, {c}/{p} — цена сверх лимита за разговор/минуту
TEXT = {
    "conv": {"ru": "{n} разговоров в месяц", "en": "{n} conversations/month", "es": "{n} conversaciones al mes",
             "ca": "{n} converses al mes", "de": "{n} Gespräche/Monat", "nl": "{n} gesprekken per maand",
             "fi": "{n} keskustelua/kk", "fr": "{n} conversations/mois", "it": "{n} conversazioni al mese",
             "pt": "{n} conversas por mês"},
    "min": {"ru": "{m} минут звонков", "en": "{m} call minutes", "es": "{m} minutos de llamadas",
            "ca": "{m} minuts de trucades", "de": "{m} Anrufminuten", "nl": "{m} belminuten",
            "fi": "{m} puheluminuuttia", "fr": "{m} minutes d'appels", "it": "{m} minuti di chiamate",
            "pt": "{m} minutos de chamadas"},
    "over": {"ru": "Сверх лимита: {c} за разговор, {p} за минуту звонка. Бот не отключается.",
             "en": "Over the limit: {c} per conversation, {p} per call minute. Your assistant never stops.",
             "es": "Por encima del límite: {c} por conversación, {p} por minuto de llamada. El asistente no se detiene.",
             "ca": "Per sobre del límit: {c} per conversa, {p} per minut de trucada. L'assistent no s'atura.",
             "de": "Über dem Limit: {c} pro Gespräch, {p} pro Anrufminute. Der Assistent schaltet sich nie ab.",
             "nl": "Boven de limiet: {c} per gesprek, {p} per belminuut. De assistent stopt nooit.",
             "fi": "Rajan ylittyessä: {c} per keskustelu, {p} per puheluminuutti. Avustaja ei pysähdy.",
             "fr": "Au-delà de la limite : {c} par conversation, {p} par minute d'appel. L'assistant ne s'arrête jamais.",
             "it": "Oltre il limite: {c} per conversazione, {p} per minuto di chiamata. L'assistente non si ferma mai.",
             "pt": "Acima do limite: {c} por conversa, {p} por minuto de chamada. O assistente nunca para."},
    "conv_def": {"ru": "Разговор — одна переписка с клиентом, сколько бы сообщений в ней ни было.",
                 "en": "A conversation is one chat with a client, however many messages it has.",
                 "es": "Una conversación es un chat con un cliente, tenga los mensajes que tenga.",
                 "ca": "Una conversa és un xat amb un client, tingui els missatges que tingui.",
                 "de": "Ein Gespräch ist ein Chat mit einem Kunden, egal wie viele Nachrichten er hat.",
                 "nl": "Een gesprek is één chat met een klant, ongeacht het aantal berichten.",
                 "fi": "Keskustelu on yksi asiakkaan kanssa käyty chat, viestien määrästä riippumatta.",
                 "fr": "Une conversation est un échange avec un client, quel que soit le nombre de messages.",
                 "it": "Una conversazione è una chat con un cliente, indipendentemente dal numero di messaggi.",
                 "pt": "Uma conversa é um chat com um cliente, independentemente do número de mensagens."},
}


def text(key: str, lang: str) -> str:
    d = TEXT[key]
    return d.get(lang) or d["en"]


def limit_line(plan: str, currency: str, lang: str) -> str:
    """«500 разговоров в месяц · 300 минут звонков» для карточки тарифа."""
    lim = limits_for(plan, currency)
    if not lim:
        return ""
    parts = [text("conv", lang).format(n=_num(lim["conversations"], lang))]
    if lim["minutes"]:
        parts.append(text("min", lang).format(m=_num(lim["minutes"], lang)))
    return " · ".join(parts)


def overage_note(currency: str, lang: str) -> str:
    return text("over", lang).format(c=money(OVERAGE["conversation"], currency, lang),
                                     p=money(OVERAGE["minute"], currency, lang)) + " " + text("conv_def", lang)


TEXT.update({
    "usage_t": {"ru": "Использование в этом месяце", "en": "Usage this month", "es": "Uso este mes",
                "ca": "Ús aquest mes", "de": "Nutzung in diesem Monat", "nl": "Gebruik deze maand",
                "fi": "Käyttö tässä kuussa", "fr": "Utilisation ce mois-ci", "it": "Utilizzo questo mese",
                "pt": "Utilização este mês"},
    "usage_conv": {"ru": "Разговоры", "en": "Conversations", "es": "Conversaciones", "ca": "Converses",
                   "de": "Gespräche", "nl": "Gesprekken", "fi": "Keskustelut", "fr": "Conversations",
                   "it": "Conversazioni", "pt": "Conversas"},
    "usage_min": {"ru": "Минуты звонков", "en": "Call minutes", "es": "Minutos de llamadas", "ca": "Minuts de trucades",
                  "de": "Anrufminuten", "nl": "Belminuten", "fi": "Puheluminuutit", "fr": "Minutes d'appels",
                  "it": "Minuti di chiamate", "pt": "Minutos de chamadas"},
    "usage_unlimited": {"ru": "Пробный период: без месячного лимита.", "en": "Free trial: no monthly limit.",
                        "es": "Periodo de prueba: sin límite mensual.", "ca": "Període de prova: sense límit mensual.",
                        "de": "Testphase: kein Monatslimit.", "nl": "Proefperiode: geen maandlimiet.",
                        "fi": "Kokeilujakso: ei kuukausirajaa.", "fr": "Période d'essai : pas de limite mensuelle.",
                        "it": "Periodo di prova: nessun limite mensile.", "pt": "Período de teste: sem limite mensal."},
    "usage_over": {"ru": "Сверх тарифа: {c} разговоров, {m} минут — {sum}. Добавится к следующему счёту.",
                   "en": "Over your plan: {c} conversations, {m} minutes — {sum}. Added to your next invoice.",
                   "es": "Por encima del plan: {c} conversaciones, {m} minutos — {sum}. Se añadirá a la próxima factura.",
                   "ca": "Per sobre del pla: {c} converses, {m} minuts — {sum}. S'afegirà a la propera factura.",
                   "de": "Über Ihrem Tarif: {c} Gespräche, {m} Minuten — {sum}. Wird der nächsten Rechnung hinzugefügt.",
                   "nl": "Boven uw abonnement: {c} gesprekken, {m} minuten — {sum}. Wordt bij de volgende factuur opgeteld.",
                   "fi": "Paketin ylitys: {c} keskustelua, {m} minuuttia — {sum}. Lisätään seuraavaan laskuun.",
                   "fr": "Au-delà de votre forfait : {c} conversations, {m} minutes — {sum}. Ajouté à votre prochaine facture.",
                   "it": "Oltre il piano: {c} conversazioni, {m} minuti — {sum}. Verrà aggiunto alla prossima fattura.",
                   "pt": "Acima do plano: {c} conversas, {m} minutos — {sum}. Será adicionado à próxima fatura."},
    "usage_upgrade": {"ru": "Выгоднее перейти на тариф выше", "en": "A higher plan would be cheaper",
                      "es": "Le sale más barato un plan superior", "ca": "Us surt més barat un pla superior",
                      "de": "Ein höherer Tarif wäre günstiger", "nl": "Een hoger abonnement is voordeliger",
                      "fi": "Isompi paketti tulisi edullisemmaksi", "fr": "Un forfait supérieur serait plus avantageux",
                      "it": "Un piano superiore converrebbe di più", "pt": "Um plano superior sairia mais barato"},
    "alert_80": {"ru": "CitaFox: использовано {pct}% разговоров по тарифу в этом месяце ({used} из {limit}). "
                       "Бот продолжит работать и сверх лимита, по {c} за разговор.",
                 "en": "CitaFox: you have used {pct}% of this month's conversations ({used} of {limit}). "
                       "Your assistant keeps working over the limit, at {c} per conversation.",
                 "es": "CitaFox: ha usado el {pct}% de las conversaciones de este mes ({used} de {limit}). "
                       "El asistente seguirá funcionando por encima del límite, a {c} por conversación.",
                 "ca": "CitaFox: heu fet servir el {pct}% de les converses d'aquest mes ({used} de {limit}). "
                       "L'assistent continuarà funcionant per sobre del límit, a {c} per conversa.",
                 "de": "CitaFox: Sie haben {pct}% der Gespräche dieses Monats genutzt ({used} von {limit}). "
                       "Der Assistent arbeitet auch über dem Limit weiter, für {c} pro Gespräch.",
                 "nl": "CitaFox: u heeft {pct}% van de gesprekken van deze maand gebruikt ({used} van {limit}). "
                       "De assistent werkt boven de limiet door, voor {c} per gesprek.",
                 "fi": "CitaFox: olet käyttänyt {pct} % tämän kuun keskusteluista ({used}/{limit}). "
                       "Avustaja jatkaa toimintaa rajan yli, hintaan {c} per keskustelu.",
                 "fr": "CitaFox : vous avez utilisé {pct} % des conversations du mois ({used} sur {limit}). "
                       "L'assistant continue au-delà de la limite, à {c} par conversation.",
                 "it": "CitaFox: hai usato il {pct}% delle conversazioni di questo mese ({used} su {limit}). "
                       "L'assistente continua a funzionare oltre il limite, a {c} per conversazione.",
                 "pt": "CitaFox: utilizou {pct}% das conversas deste mês ({used} de {limit}). "
                       "O assistente continua a funcionar acima do limite, a {c} por conversa."},
})
