"""Отправка писем через SMTP (любой провайдер: Postmark, SendGrid, Mailgun, Amazon SES, Brevo, Gmail...).

Если SMTP не настроен, письмо пишется в лог (удобно при локальном запуске) и
складывается в `outbox` — так его видят тесты.
"""
from __future__ import annotations

import asyncio
import logging
import os
import smtplib
import ssl
from dataclasses import dataclass, field
from email.message import EmailMessage
from email.utils import make_msgid
from html import escape

log = logging.getLogger("booking-bot.mail")


@dataclass
class Mailer:
    host: str = field(default_factory=lambda: os.environ.get("SMTP_HOST", ""))
    port: int = field(default_factory=lambda: int(os.environ.get("SMTP_PORT", "587")))
    user: str = field(default_factory=lambda: os.environ.get("SMTP_USER", ""))
    password: str = field(default_factory=lambda: os.environ.get("SMTP_PASSWORD", ""))
    sender: str = field(default_factory=lambda: os.environ.get("MAIL_FROM", "CitaBot <no-reply@example.com>"))
    # "starttls" (порт 587), "ssl" (порт 465) или "none" (локальный relay)
    security: str = field(default_factory=lambda: os.environ.get("SMTP_SECURITY", "starttls"))
    outbox: list[dict] = field(default_factory=list)

    @property
    def configured(self) -> bool:
        return bool(self.host)

    def _send_sync(self, msg: EmailMessage) -> None:
        if self.security == "ssl":
            with smtplib.SMTP_SSL(self.host, self.port, context=ssl.create_default_context(), timeout=20) as s:
                if self.user:
                    s.login(self.user, self.password)
                s.send_message(msg)
        else:
            with smtplib.SMTP(self.host, self.port, timeout=20) as s:
                if self.security == "starttls":
                    s.starttls(context=ssl.create_default_context())
                if self.user:
                    s.login(self.user, self.password)
                s.send_message(msg)

    async def send(self, to: str, subject: str, text: str, html: str | None = None) -> bool:
        self.outbox.append({"to": to, "subject": subject, "text": text})
        if len(self.outbox) > 100:
            del self.outbox[:50]
        if not self.configured:
            log.warning("SMTP not configured. Email to %s: %s\n%s", to, subject, text)
            return False
        msg = EmailMessage()
        msg["From"] = self.sender
        msg["To"] = to
        msg["Subject"] = subject
        msg["Message-ID"] = make_msgid(domain=self.sender.split("@")[-1].strip("> ") or None)
        msg.set_content(text)
        if html:
            msg.add_alternative(html, subtype="html")
        try:
            await asyncio.to_thread(self._send_sync, msg)
            return True
        except Exception as e:  # письмо не должно ронять запрос; ошибку видно в логах
            log.error("Email to %s failed: %s", to, e)
            return False


def render_email(kind: str, lang: str, link: str, business: str = "") -> tuple[str, str, str]:
    """(тема, текст, html) для писем: verify / reset."""
    T = EMAILS[kind].get(lang) or EMAILS[kind]["en"]
    subject = T["subject"]
    body = T["body"].format(link=link, business=business)
    html = (
        '<div style="font-family:system-ui,Segoe UI,sans-serif;max-width:520px;margin:auto;padding:24px;color:#172033">'
        '<p style="font-weight:800;font-size:20px;margin:0 0 16px">Cita<span style="color:#1463c4">Bot</span></p>'
        + "".join(f"<p>{escape(p)}</p>" for p in body.split("\n\n") if link not in p)
        + f'<p><a href="{escape(link)}" style="display:inline-block;background:#1463c4;color:#fff;padding:12px 20px;'
          f'border-radius:10px;text-decoration:none;font-weight:700">{T["button"]}</a></p>'
        + f'<p style="color:#5f6878;font-size:13px">{T["footer"]}</p></div>'
    )
    return subject, body, html


EMAILS = {
    "verify": {
        "ru": {"subject": "Подтвердите email — CitaBot", "button": "Подтвердить email",
               "body": "Здравствуйте!\n\nВы зарегистрировали «{business}» в CitaBot. Подтвердите, пожалуйста, ваш email:\n\n{link}\n\nСсылка действует 3 дня.",
               "footer": "Если вы не регистрировались, просто проигнорируйте это письмо."},
        "en": {"subject": "Confirm your email — CitaBot", "button": "Confirm email",
               "body": "Hi!\n\nYou registered “{business}” on CitaBot. Please confirm your email:\n\n{link}\n\nThe link is valid for 3 days.",
               "footer": "If you didn't sign up, just ignore this email."},
        "es": {"subject": "Confirme su email — CitaBot", "button": "Confirmar email",
               "body": "¡Hola!\n\nHa registrado «{business}» en CitaBot. Confirme su email, por favor:\n\n{link}\n\nEl enlace es válido durante 3 días.",
               "footer": "Si no se ha registrado, ignore este mensaje."},
    },
    "reset": {
        "ru": {"subject": "Восстановление пароля — CitaBot", "button": "Задать новый пароль",
               "body": "Здравствуйте!\n\nКто-то (надеемся, вы) запросил сброс пароля для аккаунта CitaBot. Чтобы задать новый пароль, откройте ссылку:\n\n{link}\n\nСсылка действует 1 час и сработает один раз.",
               "footer": "Если вы не запрашивали сброс, ничего не делайте — пароль останется прежним."},
        "en": {"subject": "Reset your password — CitaBot", "button": "Set a new password",
               "body": "Hi!\n\nSomeone (hopefully you) asked to reset the password for your CitaBot account. To set a new password, open:\n\n{link}\n\nThe link is valid for 1 hour and works once.",
               "footer": "If you didn't ask for this, do nothing — your password stays the same."},
        "es": {"subject": "Restablecer contraseña — CitaBot", "button": "Crear nueva contraseña",
               "body": "¡Hola!\n\nAlguien (esperamos que usted) ha pedido restablecer la contraseña de su cuenta de CitaBot. Para crear una nueva, abra:\n\n{link}\n\nEl enlace es válido 1 hora y funciona una sola vez.",
               "footer": "Si no lo ha pedido, no haga nada: su contraseña no cambiará."},
    },
}
