"""Настройки платформы и конфигурация отдельного бизнеса (клиники, салона, мастерской...)."""
from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from datetime import time
from pathlib import Path
from zoneinfo import ZoneInfo, available_timezones

BASE_DIR = Path(__file__).resolve().parent.parent
WEEKDAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
ID_RE = re.compile(r"^[a-z0-9_]{1,40}$")


class ConfigError(ValueError):
    """Ошибка в настройках бизнеса (показывается владельцу в кабинете)."""


@dataclass
class Service:
    id: str
    name: dict[str, str]
    duration_min: int
    price: str = ""
    notes: str = ""

    def title(self, lang: str = "es") -> str:
        return self.name.get(lang) or next(iter(self.name.values()), self.id)


@dataclass
class Staff:
    id: str
    name: str
    role: str
    services: list[str]
    languages: list[str] = field(default_factory=list)


@dataclass
class Business:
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
    business_type: str = "business"
    country: str = ""
    currency: str = "EUR"
    emergency_number: str = "112"
    booking_rules: str = ""
    medical: bool = False
    staff_label: str = "professional"

    @property
    def tz(self) -> ZoneInfo:
        return ZoneInfo(self.timezone)

    def staff_for(self, service_id: str) -> list[Staff]:
        return [s for s in self.staff.values() if service_id in s.services]


Clinic = Business  # старое имя, чтобы не ломать импорты


def _parse_time(s: str) -> time:
    try:
        h, m = str(s).strip().split(":")
        return time(int(h), int(m))
    except Exception as e:
        raise ConfigError(f"Неверное время: {s!r} (нужно ЧЧ:ММ)") from e


def _slug_id(value: str, fallback: str) -> str:
    v = re.sub(r"[^a-z0-9_]+", "_", value.lower()).strip("_")[:40]
    return v or fallback


def business_from_dict(raw: dict, business_id: str | None = None) -> Business:
    """Проверяет и превращает JSON-настройки в объект. Бросает ConfigError с понятным текстом."""
    if not isinstance(raw, dict):
        raise ConfigError("Настройки должны быть объектом")
    name = str(raw.get("name", "")).strip()
    if not name:
        raise ConfigError("Укажите название бизнеса")
    tz = raw.get("timezone") or "Europe/Madrid"
    if tz not in available_timezones():
        raise ConfigError(f"Неизвестный часовой пояс: {tz}")

    hours: dict[str, list[tuple[time, time]]] = {}
    for day in WEEKDAYS:
        ranges = []
        for pair in raw.get("hours", {}).get(day, []) or []:
            if not pair or len(pair) != 2 or not pair[0] or not pair[1]:
                continue
            a, b = _parse_time(pair[0]), _parse_time(pair[1])
            if a >= b:
                raise ConfigError(f"{day}: время открытия {a:%H:%M} должно быть раньше закрытия {b:%H:%M}")
            ranges.append((a, b))
        hours[day] = sorted(ranges)

    services: dict[str, Service] = {}
    for i, s in enumerate(raw.get("services", []) or []):
        sname = s.get("name")
        if isinstance(sname, str):
            sname = {"default": sname}
        if not sname or not any(str(v).strip() for v in sname.values()):
            continue
        sid = s.get("id") or _slug_id(next(iter(sname.values())), f"service_{i + 1}")
        if not ID_RE.match(sid):
            sid = _slug_id(sid, f"service_{i + 1}")
        while sid in services:
            sid += "_2"
        try:
            duration = int(s.get("duration_min") or 0)
        except (TypeError, ValueError):
            duration = 0
        if not 5 <= duration <= 600:
            raise ConfigError(f"Услуга «{next(iter(sname.values()))}»: длительность от 5 до 600 минут")
        services[sid] = Service(id=sid, name={k: str(v) for k, v in sname.items() if str(v).strip()},
                                duration_min=duration, price=str(s.get("price", "") or ""),
                                notes=str(s.get("notes", "") or ""))
    if not services:
        raise ConfigError("Добавьте хотя бы одну услугу")

    staff: dict[str, Staff] = {}
    for i, m in enumerate(raw.get("staff", []) or []):
        mname = str(m.get("name", "")).strip()
        if not mname:
            continue
        mid = m.get("id") or _slug_id(mname, f"staff_{i + 1}")
        if not ID_RE.match(mid):
            mid = _slug_id(mid, f"staff_{i + 1}")
        while mid in staff:
            mid += "_2"
        msvc = [x for x in (m.get("services") or []) if x in services] or list(services)
        staff[mid] = Staff(id=mid, name=mname, role=str(m.get("role", "") or ""), services=msvc,
                           languages=list(m.get("languages") or []))
    if not staff:
        raise ConfigError("Добавьте хотя бы одного сотрудника (можно себя)")

    def _int(key: str, default: int, lo: int, hi: int) -> int:
        try:
            v = int(raw.get(key, default))
        except (TypeError, ValueError):
            v = default
        return max(lo, min(hi, v))

    closed = set()
    for d in raw.get("closed_dates", []) or []:
        d = str(d).strip()
        if re.match(r"^\d{4}-\d{2}-\d{2}$", d):
            closed.add(d)

    return Business(
        id=business_id or raw.get("id") or "default",
        name=name,
        bot_name=str(raw.get("bot_name") or "Assistant").strip()[:40],
        timezone=tz,
        address=str(raw.get("address", "") or ""),
        phone_human=str(raw.get("phone_human", "") or ""),
        website=str(raw.get("website", "") or ""),
        languages=[str(x) for x in (raw.get("languages") or ["en"])][:8],
        slot_step_minutes=_int("slot_step_minutes", 15, 5, 120),
        min_notice_minutes=_int("min_notice_minutes", 60, 0, 7 * 24 * 60),
        booking_horizon_days=_int("booking_horizon_days", 30, 1, 180),
        hours=hours,
        closed_dates=closed,
        insurances_accepted=[str(x) for x in (raw.get("insurances_accepted") or []) if str(x).strip()],
        services=services,
        staff=staff,
        faq=[str(x) for x in (raw.get("faq") or []) if str(x).strip()],
        business_type=str(raw.get("business_type") or "business"),
        country=str(raw.get("country") or ""),
        currency=str(raw.get("currency") or "EUR"),
        emergency_number=str(raw.get("emergency_number") or "112"),
        booking_rules=str(raw.get("booking_rules") or ""),
        medical=bool(raw.get("medical", False)),
        staff_label=str(raw.get("staff_label") or "professional"),
    )


def load_clinic(path: str | os.PathLike | None = None) -> Business:
    path = Path(path or os.environ.get("CLINIC_CONFIG", "data/clinic.example.json"))
    if not path.is_absolute():
        path = BASE_DIR / path
    raw = json.loads(path.read_text(encoding="utf-8"))
    return business_from_dict(raw)


def _env(name: str, default: str = ""):
    return field(default_factory=lambda: os.environ.get(name, default))


@dataclass
class Settings:
    anthropic_api_key: str = _env("ANTHROPIC_API_KEY")
    model: str = _env("BOT_MODEL", "claude-sonnet-5-5")
    effort: str = _env("BOT_EFFORT", "low")
    db_path: str = _env("DB_PATH", str(BASE_DIR / "data" / "citabot.sqlite3"))
    secret_key: str = _env("SECRET_KEY")
    public_base_url: str = _env("PUBLIC_BASE_URL")
    # Телефон и WhatsApp — общие аккаунты платформы; номера закрепляются за бизнесами в кабинете.
    twilio_auth_token: str = _env("TWILIO_AUTH_TOKEN")
    twilio_account_sid: str = _env("TWILIO_ACCOUNT_SID")  # нужен для отправки SMS
    whatsapp_token: str = _env("WHATSAPP_TOKEN")
    whatsapp_verify_token: str = _env("WHATSAPP_VERIFY_TOKEN")
    whatsapp_app_secret: str = _env("WHATSAPP_APP_SECRET")
    # Оплата
    stripe_secret_key: str = _env("STRIPE_SECRET_KEY")
    stripe_webhook_secret: str = _env("STRIPE_WEBHOOK_SECRET")
    stripe_price_basic: str = _env("STRIPE_PRICE_BASIC")
    stripe_price_pro: str = _env("STRIPE_PRICE_PRO")
    stripe_price_voice: str = _env("STRIPE_PRICE_VOICE")
    # Цены в долларах для бизнесов из США/Канады
    stripe_price_basic_usd: str = _env("STRIPE_PRICE_BASIC_USD")
    stripe_price_pro_usd: str = _env("STRIPE_PRICE_PRO_USD")
    stripe_price_voice_usd: str = _env("STRIPE_PRICE_VOICE_USD")
    trial_days: str = _env("TRIAL_DAYS", "14")
    # Демо-бизнес на /b/demo для лендинга
    demo_config: str = _env("DEMO_CONFIG", "data/clinic.example.json")
    # Сколько хранить переписку в памяти (минимизация данных)
    session_ttl_minutes: str = _env("SESSION_TTL_MINUTES", "120")
    # Защита от злоупотреблений (каждое сообщение стоит денег)
    max_messages_per_session: str = _env("MAX_MESSAGES_PER_SESSION", "40")
    max_messages_per_day_trial: str = _env("MAX_MESSAGES_PER_DAY_TRIAL", "300")
    # Google Ads: ID тега (AW-...) и метка конверсии «регистрация». Пусто — тег не ставится.
    google_ads_id: str = _env("GOOGLE_ADS_ID")
    google_ads_conversion_label: str = _env("GOOGLE_ADS_CONVERSION_LABEL")
    # Палитра рекламных лендингов: teal, indigo, terracotta, forest, night, rose, ocean, graphite, violet, saffron
    landing_theme: str = _env("LANDING_THEME", "ocean")
    # Реквизиты компании для юридических страниц (/legal, /privacy, /terms, /cookies)
    company_name: str = _env("COMPANY_NAME")
    company_tax_id: str = _env("COMPANY_TAX_ID")
    company_address: str = _env("COMPANY_ADDRESS")
    company_email: str = _env("COMPANY_EMAIL")
    company_country: str = _env("COMPANY_COUNTRY", "España")
    # Представитель в ЕС (ст. 27 GDPR), если продаёт компания не из ЕС: имя/компания, адрес, email
    company_eu_rep: str = _env("COMPANY_EU_REP")
    # Google Календарь: OAuth-клиент из Google Cloud Console (тип «Веб-приложение»),
    # адрес возврата https://ДОМЕН/oauth/google/callback
    google_client_id: str = _env("GOOGLE_CLIENT_ID")
    google_client_secret: str = _env("GOOGLE_CLIENT_SECRET")
    # Email-адреса операторов платформы (через запятую) — им доступна панель /ops
    operator_emails: str = _env("OPERATOR_EMAILS")
    # Тестовый запуск без почтового сервиса: email считается подтверждённым сразу. Не для боевого режима.
    skip_email_verification: str = _env("SKIP_EMAIL_VERIFICATION")
    # Выключить защищённые cookie (только для локального запуска по http)
    insecure_cookies: str = _env("INSECURE_COOKIES", "")
    # Одноразовая ссылка первой настройки /setup?token=… (создаётся при установке сервера)
    setup_token: str = _env("SETUP_TOKEN")


def load_settings() -> Settings:
    return Settings()
