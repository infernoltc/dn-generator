"""Настройки платформы, которые оператор меняет прямо на сайте (без консоли сервера).

Хранятся в базе (таблица platform_settings) и перекрывают значения из .env.
Пустое значение в базе — значит «как в .env».
"""
from __future__ import annotations

import os
from dataclasses import fields

from .config import Settings
from .db import Database

SECRET_KEYS = ("anthropic_api_key", "twilio_auth_token", "stripe_secret_key", "stripe_webhook_secret",
               "google_client_secret")
EDITABLE = ("anthropic_api_key", "operator_emails", "twilio_account_sid", "twilio_auth_token",
            "company_name", "company_tax_id", "company_address", "company_email", "company_country",
            "company_eu_rep", "google_client_id", "google_client_secret")


class PlatformConfig:
    def __init__(self, db: Database, settings: Settings):
        self.db, self.settings = db, settings
        names = {f.name for f in fields(Settings)}
        self._env = {k: getattr(settings, k) for k in EDITABLE if k in names}
        self.apply()

    def raw(self, key: str) -> str:
        r = self.db.one("SELECT value FROM platform_settings WHERE key=?", (key,))
        return r["value"] if r else ""

    def set(self, key: str, value: str) -> None:
        self.db.execute("INSERT INTO platform_settings (key, value) VALUES (?, ?)"
                        " ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, value.strip()))
        self.apply()

    def apply(self) -> None:
        for key, env_value in self._env.items():
            setattr(self.settings, key, self.raw(key) or env_value)

    @property
    def setup_done(self) -> bool:
        return self.raw("setup_done") == "1"

    def add_operator(self, email: str) -> None:
        emails = [e.strip().lower() for e in self.settings.operator_emails.split(",") if e.strip()]
        if email.lower() not in emails:
            emails.append(email.lower())
        self.set("operator_emails", ",".join(emails))


def mask(value: str) -> str:
    if not value:
        return ""
    return ("•" * 6 + value[-4:]) if len(value) > 8 else "•" * 6


class LazyClaude:
    """Клиент Claude, который берёт ключ из текущих настроек: новый ключ работает сразу, без перезапуска."""

    def __init__(self, settings: Settings):
        self.settings = settings
        self._key: str | None = None
        self._client = None

    def current(self):
        key = self.settings.anthropic_api_key or os.environ.get("ANTHROPIC_API_KEY", "")
        if self._client is None or key != self._key:
            import anthropic
            # без ключа запросы получат 401 и бот ответит запасной фразой, а не упадёт
            self._client = anthropic.Anthropic(api_key=key or "not-configured")
            self._key = key
        return self._client

    def __getattr__(self, name):
        return getattr(self.current(), name)
