"""SMS через Twilio (главный текстовый канал в США). Номер тот же, что и для звонков бизнеса.

Входящее SMS приходит вебхуком, ответ уходит отдельным запросом к Twilio REST API —
так бот может думать дольше 15 секунд, которые Twilio ждёт ответа на вебхук.

Отписка: на «STOP» и похожие слова Twilio отвечает сам (Advanced Opt-Out) и больше
не доставляет наши сообщения этому номеру; бот на такие слова не отвечает.
Для отправки SMS в США номер должен пройти регистрацию A2P 10DLC в Twilio.
"""
from __future__ import annotations

import logging

import httpx

log = logging.getLogger("booking-bot.sms")

# стандартные ключевые слова отписки/справки Twilio
OPT_OUT = {"STOP", "STOPALL", "UNSUBSCRIBE", "CANCEL", "END", "QUIT", "OPTOUT", "REVOKE", "START", "UNSTOP",
           "YES", "HELP", "INFO"}
MAX_LEN = 1500


def is_keyword(body: str) -> bool:
    """Одно служебное слово целиком (а не «I want to cancel my booking»)."""
    return body.strip().upper().rstrip(".!") in OPT_OUT


async def send_sms(account_sid: str, auth_token: str, from_number: str, to: str, body: str) -> bool:
    if not account_sid or not auth_token:
        log.warning("Twilio is not configured; SMS to %s not sent: %s", to, body)
        return False
    async with httpx.AsyncClient(timeout=20) as http:
        r = await http.post(f"https://api.twilio.com/2010-04-01/Accounts/{account_sid}/Messages.json",
                            data={"From": from_number, "To": to, "Body": body[:MAX_LEN]},
                            auth=(account_sid, auth_token))
    if r.status_code >= 300:
        log.error("SMS send failed %s: %s", r.status_code, r.text[:300])
        return False
    return True
