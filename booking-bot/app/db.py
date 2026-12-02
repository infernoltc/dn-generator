"""SQLite: одна база на всю платформу. Каждая строка записей привязана к бизнесу (clinic_id = tenant id)."""
from __future__ import annotations

import sqlite3
import threading
from pathlib import Path

from .config import BASE_DIR

SCHEMA = """
CREATE TABLE IF NOT EXISTS tenants (
    id TEXT PRIMARY KEY,
    slug TEXT UNIQUE NOT NULL,
    config TEXT NOT NULL,
    niche TEXT,
    ui_lang TEXT NOT NULL DEFAULT 'ru',
    plan TEXT NOT NULL DEFAULT 'trial',
    trial_ends_at TEXT,
    stripe_customer_id TEXT,
    stripe_subscription_id TEXT,
    telegram_token TEXT,
    telegram_secret TEXT,
    telegram_username TEXT,
    owner_link_code TEXT,
    owner_tg_chat_id TEXT,
    voice_number TEXT UNIQUE,
    wa_phone_number_id TEXT UNIQUE,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS users (
    id TEXT PRIMARY KEY,
    email TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    tenant_id TEXT NOT NULL REFERENCES tenants(id),
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS bookings (
    id TEXT PRIMARY KEY,
    clinic_id TEXT NOT NULL,
    service_id TEXT NOT NULL,
    staff_id TEXT NOT NULL,
    start TEXT NOT NULL,
    end TEXT NOT NULL,
    patient_name TEXT NOT NULL,
    patient_phone TEXT NOT NULL,
    insurance TEXT,
    language TEXT,
    channel TEXT,
    notes TEXT,
    status TEXT NOT NULL DEFAULT 'confirmed',
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_bookings_staff ON bookings(clinic_id, staff_id, start);
CREATE INDEX IF NOT EXISTS idx_bookings_phone ON bookings(clinic_id, patient_phone);
CREATE TABLE IF NOT EXISTS callbacks (
    id TEXT PRIMARY KEY,
    clinic_id TEXT NOT NULL,
    patient_name TEXT,
    patient_phone TEXT NOT NULL,
    reason TEXT NOT NULL,
    urgent INTEGER NOT NULL DEFAULT 0,
    language TEXT,
    channel TEXT,
    status TEXT NOT NULL DEFAULT 'open',
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_callbacks ON callbacks(clinic_id, status);
CREATE TABLE IF NOT EXISTS email_tokens (
    token_hash TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    purpose TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    used_at TEXT,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_email_tokens_user ON email_tokens(user_id, purpose);
CREATE TABLE IF NOT EXISTS platform_settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS ops_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    at TEXT NOT NULL,
    operator TEXT NOT NULL,
    tenant_id TEXT,
    action TEXT NOT NULL,
    details TEXT
);
CREATE TABLE IF NOT EXISTS usage (
    tenant_id TEXT NOT NULL,
    day TEXT NOT NULL,
    messages INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (tenant_id, day)
);
CREATE TABLE IF NOT EXISTS usage_alerts (
    tenant_id TEXT NOT NULL,
    month TEXT NOT NULL,
    level INTEGER NOT NULL,
    sent_at TEXT NOT NULL,
    PRIMARY KEY (tenant_id, month, level)
);
"""


class Database:
    """Общее соединение + блокировка (SQLite и один процесс uvicorn — достаточно для старта)."""

    def __init__(self, path: str | Path = ":memory:"):
        if path != ":memory:":
            path = Path(path)
            if not path.is_absolute():
                path = BASE_DIR / path
            path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(path), check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.lock = threading.RLock()
        with self.lock:
            self.conn.execute("PRAGMA journal_mode=WAL") if path != ":memory:" else None
            self.conn.executescript(SCHEMA)
            self._migrate()

    # колонки, добавленные после первой версии: старые базы дополняются автоматически
    MIGRATIONS = {
        "users": {"email_verified_at": "TEXT", "session_version": "INTEGER NOT NULL DEFAULT 0",
                  "last_login_at": "TEXT"},
        "tenants": {"source": "TEXT", "notify_email": "INTEGER NOT NULL DEFAULT 1",
                    "gcal_refresh_token": "TEXT", "gcal_email": "TEXT", "gcal_calendar_id": "TEXT"},
        "bookings": {"gcal_event_id": "TEXT"},
        # разговоры и секунды звонков за день: из них считаются лимиты тарифа (app/limits.py)
        "usage": {"conversations": "INTEGER NOT NULL DEFAULT 0", "voice_seconds": "INTEGER NOT NULL DEFAULT 0"},  # откуда пришёл бизнес: utm-метки, gclid, рекламный лендинг
    }

    def _migrate(self) -> None:
        for table, cols in self.MIGRATIONS.items():
            have = {r[1] for r in self.conn.execute(f"PRAGMA table_info({table})")}
            for col, ddl in cols.items():
                if col not in have:
                    self.conn.execute(f"ALTER TABLE {table} ADD COLUMN {col} {ddl}")
        self.conn.commit()

    def execute(self, sql: str, args: tuple | list = ()) -> sqlite3.Cursor:
        with self.lock:
            cur = self.conn.execute(sql, args)
            self.conn.commit()
            return cur

    def one(self, sql: str, args: tuple | list = ()) -> sqlite3.Row | None:
        with self.lock:
            return self.conn.execute(sql, args).fetchone()

    def all(self, sql: str, args: tuple | list = ()) -> list[sqlite3.Row]:
        with self.lock:
            return self.conn.execute(sql, args).fetchall()
