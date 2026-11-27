"""Настройки приложения и конфигурация клиники."""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from datetime import time
from pathlib import Path
from zoneinfo import ZoneInfo

BASE_DIR = Path(__file__).resolve().parent.parent
WEEKDAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]


@dataclass
class Service:
    id: str
    name: dict[str, str]
    duration_min: int
    price: str = ""
    notes: str = ""

    def title(self, lang: str = "es") -> str:
        return self.name.get(lang) or self.name.get("es") or self.id


@dataclass
class Staff:
    id: str
    name: str
    role: str
    services: list[str]
    languages: list[str] = field(default_factory=lambda: ["es"])


@dataclass
class Clinic:
    id: str
    name: str
    bot_name: str
    timezone: str
    address: str
    phone_human: str
    website: str
    languages: list[str]
    slot_step_minutes: int
    min_notice_minutes: int
    booking_horizon_days: int
    hours: dict[str, list[tuple[time, time]]]
    closed_dates: set[str]
    insurances_accepted: list[str]
    services: dict[str, Service]
    staff: dict[str, Staff]
    faq: list[str]

    @property
    def tz(self) -> ZoneInfo:
        return ZoneInfo(self.timezone)

    def staff_for(self, service_id: str) -> list[Staff]:
        return [s for s in self.staff.values() if service_id in s.services]


def _parse_time(s: str) -> time:
    h, m = s.split(":")
    return time(int(h), int(m))


def load_clinic(path: str | os.PathLike | None = None) -> Clinic:
    path = Path(path or os.environ.get("CLINIC_CONFIG", "data/clinic.example.json"))
    if not path.is_absolute():
        path = BASE_DIR / path
    raw = json.loads(path.read_text(encoding="utf-8"))
    hours = {
        day: [(_parse_time(a), _parse_time(b)) for a, b in raw["hours"].get(day, [])]
        for day in WEEKDAYS
    }
    return Clinic(
        id=raw["id"],
        name=raw["name"],
        bot_name=raw.get("bot_name", "Asistente"),
        timezone=raw.get("timezone", "Europe/Madrid"),
        address=raw.get("address", ""),
        phone_human=raw.get("phone_human", ""),
        website=raw.get("website", ""),
        languages=raw.get("languages", ["es"]),
        slot_step_minutes=raw.get("slot_step_minutes", 15),
        min_notice_minutes=raw.get("min_notice_minutes", 60),
        booking_horizon_days=raw.get("booking_horizon_days", 30),
        hours=hours,
        closed_dates=set(raw.get("closed_dates", [])),
        insurances_accepted=raw.get("insurances_accepted", []),
        services={s["id"]: Service(**s) for s in raw["services"]},
        staff={s["id"]: Staff(**s) for s in raw["staff"]},
        faq=raw.get("faq", []),
    )


def _env(name: str, default: str = ""):
    return field(default_factory=lambda: os.environ.get(name, default))


@dataclass
class Settings:
    model: str = _env("BOT_MODEL", "claude-opus-5-5")
    effort: str = _env("BOT_EFFORT", "low")
    db_path: str = _env("DB_PATH", str(BASE_DIR / "data" / "bookings.sqlite3"))
    admin_password: str = _env("ADMIN_PASSWORD")
    public_base_url: str = _env("PUBLIC_BASE_URL")
    twilio_auth_token: str = _env("TWILIO_AUTH_TOKEN")
    whatsapp_token: str = _env("WHATSAPP_TOKEN")
    whatsapp_phone_number_id: str = _env("WHATSAPP_PHONE_NUMBER_ID")
    whatsapp_verify_token: str = _env("WHATSAPP_VERIFY_TOKEN")
    whatsapp_app_secret: str = _env("WHATSAPP_APP_SECRET")
    # Сколько хранить переписку в памяти (GDPR: минимизация данных)
    session_ttl_minutes: str = _env("SESSION_TTL_MINUTES", "120")


def load_settings() -> Settings:
    return Settings()
