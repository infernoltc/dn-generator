"""Telegram: у каждого бизнеса свой бот (токен от @BotFather), вебхук на нашу платформу."""
from __future__ import annotations

import logging
import re

import httpx

log = logging.getLogger("booking-bot.telegram")
API = "https://api.telegram.org"
TOKEN_RE = re.compile(r"^\d{5,15}:[A-Za-z0-9_-]{30,60}$")


class TelegramError(Exception):
    pass


async def _call(token: str, method: str, payload: dict | None = None) -> dict:
    async with httpx.AsyncClient(timeout=15) as http:
        r = await http.post(f"{API}/bot{token}/{method}", json=payload or {})
    try:
        data = r.json()
    except ValueError:
        raise TelegramError(f"{method}: HTTP {r.status_code}")
    if not data.get("ok"):
        raise TelegramError(f"{method}: {data.get('description', 'error')}")
    return data["result"]


async def connect(token: str, webhook_url: str, secret: str) -> str:
    """Проверяет токен, ставит вебхук и команды. Возвращает @username бота."""
    token = token.strip()
    if not TOKEN_RE.match(token):
        raise TelegramError("bad token format")
    me = await _call(token, "getMe")
    await _call(token, "setWebhook", {"url": webhook_url, "secret_token": secret,
                                       "allowed_updates": ["message"], "drop_pending_updates": True})
    return me.get("username") or ""


async def disconnect(token: str) -> None:
    try:
        await _call(token, "deleteWebhook", {"drop_pending_updates": True})
    except Exception as e:  # бот мог быть удалён — не мешаем отключению
        log.warning("deleteWebhook failed: %s", e)


async def send_message(token: str, chat_id: str | int, text: str) -> None:
    try:
        await _call(token, "sendMessage", {"chat_id": chat_id, "text": text[:4000],
                                            "disable_web_page_preview": True})
    except Exception as e:
        log.error("Telegram send failed: %s", e)


async def send_typing(token: str, chat_id: str | int) -> None:
    try:
        await _call(token, "sendChatAction", {"chat_id": chat_id, "action": "typing"})
    except Exception:
        pass


def parse_update(update: dict) -> dict | None:
    """Сообщение из апдейта: {chat_id, text, user_id, first_name, phone}. Только личные чаты."""
    msg = update.get("message") or {}
    chat = msg.get("chat") or {}
    if not msg or chat.get("type") != "private":
        return None
    contact = msg.get("contact") or {}
    phone = None
    # номер подтверждён Telegram только если контакт принадлежит самому отправителю
    if contact and contact.get("user_id") == (msg.get("from") or {}).get("id"):
        phone = contact.get("phone_number")
    return {
        "chat_id": chat.get("id"),
        "text": msg.get("text") or "",
        "user_id": (msg.get("from") or {}).get("id"),
        "first_name": (msg.get("from") or {}).get("first_name"),
        "lang": (msg.get("from") or {}).get("language_code"),
        "phone": phone,
    }
