"""WhatsApp через официальный WhatsApp Business Cloud API (Meta)."""
from __future__ import annotations

import hashlib
import hmac
import logging

import httpx

log = logging.getLogger("booking-bot.whatsapp")
GRAPH_URL = "https://graph.facebook.com/v21.0"

NON_TEXT_REPLY = {
    "es": "Por ahora solo puedo leer mensajes de texto. ¿Me lo puede escribir, por favor?",
}


def valid_signature(app_secret: str, raw_body: bytes, header: str | None) -> bool:
    """Проверка X-Hub-Signature-256: запрос действительно пришёл от Meta."""
    if not header or not header.startswith("sha256="):
        return False
    expected = hmac.new(app_secret.encode(), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, header.removeprefix("sha256="))


def extract_messages(payload: dict) -> list[dict]:
    """Достаёт входящие сообщения из вебхука: [{from, id, type, text, name}]."""
    out = []
    for entry in payload.get("entry", []):
        for change in entry.get("changes", []):
            value = change.get("value", {})
            names = {c.get("wa_id"): c.get("profile", {}).get("name") for c in value.get("contacts", [])}
            for msg in value.get("messages", []):
                text = None
                if msg.get("type") == "text":
                    text = msg.get("text", {}).get("body")
                elif msg.get("type") == "interactive":
                    inter = msg.get("interactive", {})
                    reply = inter.get("button_reply") or inter.get("list_reply") or {}
                    text = reply.get("title")
                elif msg.get("type") == "button":
                    text = msg.get("button", {}).get("text")
                out.append({
                    "from": msg.get("from"),
                    "id": msg.get("id"),
                    "type": msg.get("type"),
                    "text": text,
                    "name": names.get(msg.get("from")),
                })
    return out


async def send_text(token: str, phone_number_id: str, to: str, text: str) -> None:
    if not token or not phone_number_id:
        log.warning("WhatsApp is not configured; reply to %s not sent: %s", to, text)
        return
    async with httpx.AsyncClient(timeout=15) as http:
        r = await http.post(
            f"{GRAPH_URL}/{phone_number_id}/messages",
            headers={"Authorization": f"Bearer {token}"},
            json={"messaging_product": "whatsapp", "to": to, "type": "text",
                  "text": {"body": text[:4096], "preview_url": False}},
        )
        if r.status_code >= 300:
            log.error("WhatsApp send failed %s: %s", r.status_code, r.text[:500])
