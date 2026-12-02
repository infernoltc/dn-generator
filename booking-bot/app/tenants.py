"""Бизнесы (тенанты), владельцы, тарифы, расход сообщений и авторизация."""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import re
import secrets
import time
import unicodedata
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .config import BASE_DIR, Business, ConfigError, business_from_dict
from .db import Database
from .niches import NICHES, build_config

UTC = timezone.utc
PAID_PLANS = {"basic", "pro", "voice"}
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
RESERVED_SLUGS = {"app", "api", "admin", "login", "signup", "logout", "static", "webhooks", "voice", "widget", "b",
                  "health", "billing", "www"}

_TRANSLIT = dict(zip("абвгдеёжзийклмнопрстуфхцчшщъыьэюя",
                     ["a", "b", "v", "g", "d", "e", "e", "zh", "z", "i", "y", "k", "l", "m", "n", "o", "p", "r", "s", "t",
                      "u", "f", "h", "ts", "ch", "sh", "sch", "", "y", "", "e", "yu", "ya"]))


def now_utc() -> datetime:
    return datetime.now(UTC)


def slugify(text: str) -> str:
    text = "".join(_TRANSLIT.get(ch, ch) for ch in text.lower())
    # á→a, ñ→n, ç→c, ü→u, ł→l: убираем диакритику, чтобы «Salón Rosa» стал salon-rosa
    text = unicodedata.normalize("NFKD", text.replace("ł", "l").replace("ß", "ss"))
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    text = re.sub(r"[^a-z0-9]+", "-", text).strip("-")
    return text[:40] or "business"


# ---------------------------------------------------------------- passwords
def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=2 ** 14, r=8, p=1, dklen=32)
    return "scrypt$" + base64.b64encode(salt).decode() + "$" + base64.b64encode(digest).decode()


def verify_password(password: str, stored: str) -> bool:
    try:
        _, salt_b64, digest_b64 = stored.split("$")
        digest = hashlib.scrypt(password.encode(), salt=base64.b64decode(salt_b64), n=2 ** 14, r=8, p=1, dklen=32)
        return hmac.compare_digest(digest, base64.b64decode(digest_b64))
    except Exception:
        return False


# ------------------------------------------------------------ session cookie
class Signer:
    """Подписанные значения для cookie сессии (HMAC-SHA256)."""

    def __init__(self, secret: str):
        self.key = secret.encode()

    @classmethod
    def from_settings(cls, secret: str) -> "Signer":
        if not secret:
            path = BASE_DIR / "data" / ".secret_key"
            path.parent.mkdir(parents=True, exist_ok=True)
            if not path.exists():
                path.write_text(secrets.token_urlsafe(48))
                path.chmod(0o600)
            secret = path.read_text().strip()
        return cls(secret)

    def sign(self, value: str, ttl_seconds: int) -> str:
        payload = f"{value}|{int(time.time()) + ttl_seconds}"
        mac = hmac.new(self.key, payload.encode(), hashlib.sha256).hexdigest()
        return base64.urlsafe_b64encode(f"{payload}|{mac}".encode()).decode()

    def unsign(self, token: str | None) -> str | None:
        if not token:
            return None
        try:
            value, expires, mac = base64.urlsafe_b64decode(token.encode()).decode().rsplit("|", 2)
        except Exception:
            return None
        expected = hmac.new(self.key, f"{value}|{expires}".encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(mac, expected) or int(expires) < time.time():
            return None
        return value


# ------------------------------------------------------------------ tenants
@dataclass
class Tenant:
    id: str
    slug: str
    config: dict
    niche: str
    ui_lang: str
    plan: str
    trial_ends_at: str | None
    stripe_customer_id: str | None
    stripe_subscription_id: str | None
    telegram_token: str | None
    telegram_secret: str | None
    telegram_username: str | None
    owner_link_code: str | None
    owner_tg_chat_id: str | None
    voice_number: str | None
    wa_phone_number_id: str | None
    created_at: str
    updated_at: str
    source: str | None = None
    notify_email: int = 1
    gcal_refresh_token: str | None = None
    gcal_email: str | None = None
    gcal_calendar_id: str | None = None

    @property
    def currency(self) -> str:
        """Валюта оплаты: доллары для США и Канады, иначе евро."""
        return "USD" if str(self.config.get("currency", "")).upper() in ("USD", "CAD") else "EUR"

    def business(self) -> Business:
        return business_from_dict(self.config, business_id=self.id)

    @property
    def trial_active(self) -> bool:
        return self.plan == "trial" and bool(self.trial_ends_at) and \
            datetime.fromisoformat(self.trial_ends_at) > now_utc()

    @property
    def active(self) -> bool:
        return self.plan in PAID_PLANS or self.trial_active or self.plan == "demo"

    @property
    def trial_days_left(self) -> int:
        if not self.trial_ends_at:
            return 0
        return max(0, (datetime.fromisoformat(self.trial_ends_at) - now_utc()).days + 1)

    @property
    def voice_allowed(self) -> bool:
        # в долларовой сетке телефон входит уже в средний тариф (Phone + Chat)
        return self.plan in ("voice", "demo") or self.trial_active or (self.plan == "pro" and self.currency == "USD")


class SignupError(ValueError):
    pass


class TenantRepo:
    def __init__(self, db: Database, trial_days: int = 14):
        self.db = db
        self.trial_days = trial_days

    @staticmethod
    def _row(r) -> Tenant | None:
        if r is None:
            return None
        d = dict(r)
        d["config"] = json.loads(d["config"])
        return Tenant(**d)

    def get(self, tenant_id: str) -> Tenant | None:
        return self._row(self.db.one("SELECT * FROM tenants WHERE id=?", (tenant_id,)))

    def by_slug(self, slug: str) -> Tenant | None:
        return self._row(self.db.one("SELECT * FROM tenants WHERE slug=?", (slug.lower(),)))

    def by_voice_number(self, number: str) -> Tenant | None:
        return self._row(self.db.one("SELECT * FROM tenants WHERE voice_number=?", (number,)))

    def by_wa_phone_id(self, phone_number_id: str) -> Tenant | None:
        return self._row(self.db.one("SELECT * FROM tenants WHERE wa_phone_number_id=?", (phone_number_id,)))

    def by_owner_code(self, code: str) -> Tenant | None:
        return self._row(self.db.one("SELECT * FROM tenants WHERE owner_link_code=?", (code,)))

    def _unique_slug(self, base: str) -> str:
        slug = base if base not in RESERVED_SLUGS else base + "-1"
        while self.db.one("SELECT 1 FROM tenants WHERE slug=?", (slug,)):
            slug = f"{base}-{secrets.token_hex(2)}"
        return slug

    def create(self, config: dict, niche: str, ui_lang: str = "ru", slug: str | None = None,
               plan: str = "trial", tenant_id: str | None = None) -> Tenant:
        tenant_id = tenant_id or "t_" + secrets.token_hex(6)
        business_from_dict(config, business_id=tenant_id)  # проверка
        now = now_utc().isoformat()
        trial_end = (now_utc() + timedelta(days=self.trial_days)).isoformat() if plan == "trial" else None
        self.db.execute(
            "INSERT INTO tenants (id, slug, config, niche, ui_lang, plan, trial_ends_at, owner_link_code, created_at,"
            " updated_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
            (tenant_id, self._unique_slug(slug or slugify(config["name"])), json.dumps(config, ensure_ascii=False),
             niche, ui_lang, plan, trial_end, secrets.token_hex(4).upper(), now, now),
        )
        return self.get(tenant_id)

    def signup(self, email: str, password: str, business_name: str, niche: str, country: str,
               client_languages: list[str] | None, owner_name: str = "", ui_lang: str = "ru",
               source: str | None = None) -> tuple[Tenant, str]:
        email = email.strip().lower()
        if not EMAIL_RE.match(email):
            raise SignupError("email")
        if len(password) < 8:
            raise SignupError("password")
        if not business_name.strip():
            raise SignupError("name")
        if niche not in NICHES:
            niche = "other"
        if self.db.one("SELECT 1 FROM users WHERE email=?", (email,)):
            raise SignupError("exists")
        tenant = self.create(build_config(niche, country, business_name, client_languages, owner_name, ui_lang),
                             niche, ui_lang)
        if source:
            self.db.execute("UPDATE tenants SET source=? WHERE id=?", (source[:500], tenant.id))
        user_id = "u_" + secrets.token_hex(6)
        self.db.execute("INSERT INTO users (id, email, password_hash, tenant_id, created_at) VALUES (?,?,?,?,?)",
                        (user_id, email, hash_password(password), tenant.id, now_utc().isoformat()))
        return tenant, user_id

    def login(self, email: str, password: str) -> str | None:
        r = self.db.one("SELECT id, password_hash FROM users WHERE email=?", (email.strip().lower(),))
        if r and verify_password(password, r["password_hash"]):
            self.db.execute("UPDATE users SET last_login_at=? WHERE id=?", (now_utc().isoformat(), r["id"]))
            return r["id"]
        # одинаковое время ответа, чтобы не угадывать существующие email
        verify_password(password, hash_password("x" * 8))
        return None

    def user(self, user_id: str) -> dict | None:
        r = self.db.one("SELECT id, email, tenant_id, email_verified_at, session_version, created_at, last_login_at"
                        " FROM users WHERE id=?", (user_id,))
        return dict(r) if r else None

    def user_by_email(self, email: str) -> dict | None:
        r = self.db.one("SELECT id FROM users WHERE email=?", (email.strip().lower(),))
        return self.user(r["id"]) if r else None

    def owner_of(self, tenant_id: str) -> dict | None:
        r = self.db.one("SELECT id FROM users WHERE tenant_id=? ORDER BY created_at LIMIT 1", (tenant_id,))
        return self.user(r["id"]) if r else None

    # ------------------------------------------------ email tokens / password
    @staticmethod
    def _hash_token(raw: str) -> str:
        return hashlib.sha256(raw.encode()).hexdigest()

    def create_token(self, user_id: str, purpose: str, ttl: timedelta) -> str:
        """Одноразовая ссылка (подтверждение email / сброс пароля). В базе хранится только хеш."""
        raw = secrets.token_urlsafe(32)
        now = now_utc()
        # старые неиспользованные ссылки того же типа больше не действуют
        self.db.execute("UPDATE email_tokens SET used_at=? WHERE user_id=? AND purpose=? AND used_at IS NULL",
                        (now.isoformat(), user_id, purpose))
        self.db.execute("INSERT INTO email_tokens (token_hash, user_id, purpose, expires_at, created_at)"
                        " VALUES (?,?,?,?,?)", (self._hash_token(raw), user_id, purpose, (now + ttl).isoformat(),
                                               now.isoformat()))
        return raw

    def peek_token(self, raw: str, purpose: str) -> str | None:
        r = self.db.one("SELECT user_id, expires_at, used_at FROM email_tokens WHERE token_hash=? AND purpose=?",
                        (self._hash_token(raw or ""), purpose))
        if not r or r["used_at"] or datetime.fromisoformat(r["expires_at"]) < now_utc():
            return None
        return r["user_id"]

    def consume_token(self, raw: str, purpose: str) -> str | None:
        user_id = self.peek_token(raw, purpose)
        if user_id:
            self.db.execute("UPDATE email_tokens SET used_at=? WHERE token_hash=?",
                            (now_utc().isoformat(), self._hash_token(raw)))
        return user_id

    def mark_verified(self, user_id: str) -> None:
        self.db.execute("UPDATE users SET email_verified_at=COALESCE(email_verified_at, ?) WHERE id=?",
                        (now_utc().isoformat(), user_id))

    def set_password(self, user_id: str, password: str) -> None:
        """Новый пароль + выход со всех устройств (меняется версия сессии)."""
        if len(password) < 8:
            raise SignupError("password")
        self.db.execute("UPDATE users SET password_hash=?, session_version=session_version+1 WHERE id=?",
                        (hash_password(password), user_id))

    # -------------------------------------------------------------- operator
    def list_for_ops(self, query: str = "", plan: str = "", limit: int = 200) -> list[dict]:
        since = (now_utc().date() - timedelta(days=30)).isoformat()
        since_ts = (now_utc() - timedelta(days=30)).isoformat()
        sql = """
            SELECT t.id, t.slug, t.niche, t.plan, t.trial_ends_at, t.created_at, t.telegram_username, t.source,
                   t.voice_number, t.wa_phone_number_id, json_extract(t.config, '$.name') AS name,
                   json_extract(t.config, '$.country') AS country,
                   u.email, u.email_verified_at, u.last_login_at,
                   (SELECT COALESCE(SUM(messages), 0) FROM usage WHERE tenant_id=t.id AND day>=?) AS messages_30,
                   (SELECT COUNT(*) FROM bookings WHERE clinic_id=t.id AND created_at>=?) AS bookings_30
            FROM tenants t LEFT JOIN users u ON u.tenant_id = t.id
            WHERE 1=1"""
        args: list = [since, since_ts]
        if query:
            sql += (" AND (t.slug LIKE ? OR u.email LIKE ? OR json_extract(t.config, '$.name') LIKE ? OR t.id = ?"
                    " OR t.source LIKE ?)")
            q = f"%{query.strip()}%"
            args += [q, q, q, query.strip(), q]
        if plan:
            sql += " AND t.plan = ?"
            args.append(plan)
        sql += " ORDER BY t.created_at DESC LIMIT ?"
        args.append(limit)
        return [dict(r) for r in self.db.all(sql, args)]

    def platform_stats(self) -> dict:
        now = now_utc().isoformat()
        r = self.db.one(
            "SELECT COUNT(*) AS total,"
            " SUM(plan='trial' AND trial_ends_at > ?) AS trial_active,"
            " SUM(plan='trial' AND trial_ends_at <= ?) AS trial_expired,"
            " SUM(plan='basic') AS basic, SUM(plan='pro') AS pro, SUM(plan='voice') AS voice,"
            " SUM(plan='expired') AS expired FROM tenants WHERE plan != 'demo'", (now, now))
        d = {k: (r[k] or 0) for k in r.keys()}
        from .billing import PLANS
        d["mrr_eur"] = sum(d[p] * PLANS[p]["price_eur"] for p in PLANS)
        today = now_utc().date().isoformat()
        m = self.db.one("SELECT COALESCE(SUM(messages),0) AS m FROM usage WHERE day=?", (today,))
        d["messages_today"] = m["m"] if m else 0
        week = (now_utc() - timedelta(days=7)).isoformat()
        d["signups_7d"] = self.db.one("SELECT COUNT(*) AS c FROM users WHERE created_at>=?", (week,))["c"]
        return d

    def log_ops(self, operator: str, tenant_id: str | None, action: str, details: str = "") -> None:
        self.db.execute("INSERT INTO ops_log (at, operator, tenant_id, action, details) VALUES (?,?,?,?,?)",
                        (now_utc().isoformat(), operator, tenant_id, action, details[:1000]))

    def ops_log(self, tenant_id: str | None = None, limit: int = 50) -> list[dict]:
        if tenant_id:
            rows = self.db.all("SELECT * FROM ops_log WHERE tenant_id=? ORDER BY id DESC LIMIT ?", (tenant_id, limit))
        else:
            rows = self.db.all("SELECT * FROM ops_log ORDER BY id DESC LIMIT ?", (limit,))
        return [dict(r) for r in rows]

    def update_config(self, tenant_id: str, raw: dict) -> Tenant:
        business_from_dict(raw, business_id=tenant_id)  # бросит ConfigError
        self.db.execute("UPDATE tenants SET config=?, updated_at=? WHERE id=?",
                        (json.dumps(raw, ensure_ascii=False), now_utc().isoformat(), tenant_id))
        return self.get(tenant_id)

    ALLOWED_FIELDS = {"ui_lang", "plan", "trial_ends_at", "stripe_customer_id", "stripe_subscription_id",
                      "telegram_token", "telegram_secret", "telegram_username", "owner_link_code",
                      "owner_tg_chat_id", "voice_number", "wa_phone_number_id", "slug", "notify_email",
                      "gcal_refresh_token", "gcal_email", "gcal_calendar_id"}

    def set(self, tenant_id: str, **fields) -> Tenant:
        bad = set(fields) - self.ALLOWED_FIELDS
        if bad:
            raise ValueError(f"fields not allowed: {bad}")
        if "slug" in fields:
            slug = slugify(fields["slug"])
            other = self.by_slug(slug)
            if slug in RESERVED_SLUGS or (other and other.id != tenant_id):
                raise ConfigError("slug")
            fields["slug"] = slug
        cols = ", ".join(f"{k}=?" for k in fields)
        self.db.execute(f"UPDATE tenants SET {cols}, updated_at=? WHERE id=?",
                        (*fields.values(), now_utc().isoformat(), tenant_id))
        return self.get(tenant_id)

    # ------------------------------------------------------------- usage
    def count_message(self, tenant_id: str) -> int:
        day = now_utc().date().isoformat()
        self.db.execute(
            "INSERT INTO usage (tenant_id, day, messages) VALUES (?,?,1) "
            "ON CONFLICT(tenant_id, day) DO UPDATE SET messages = messages + 1", (tenant_id, day))
        r = self.db.one("SELECT messages FROM usage WHERE tenant_id=? AND day=?", (tenant_id, day))
        return r["messages"] if r else 0

    def _bump(self, tenant_id: str, column: str, amount: int) -> None:
        day = now_utc().date().isoformat()
        self.db.execute(
            f"INSERT INTO usage (tenant_id, day, {column}) VALUES (?,?,?) "
            f"ON CONFLICT(tenant_id, day) DO UPDATE SET {column} = {column} + excluded.{column}",
            (tenant_id, day, amount))

    def count_conversation(self, tenant_id: str) -> int:
        """Новый разговор клиента с ботом. Возвращает число разговоров за текущий месяц."""
        self._bump(tenant_id, "conversations", 1)
        return self.month_usage(tenant_id)["conversations"]

    def add_voice_seconds(self, tenant_id: str, seconds: int) -> None:
        if seconds > 0:
            self._bump(tenant_id, "voice_seconds", int(seconds))

    def month_usage(self, tenant_id: str, month: str | None = None) -> dict:
        """{'conversations': N, 'minutes': M} за месяц «YYYY-MM» (по умолчанию текущий, UTC)."""
        month = month or now_utc().strftime("%Y-%m")
        r = self.db.one("SELECT SUM(conversations) AS c, SUM(voice_seconds) AS s FROM usage "
                        "WHERE tenant_id=? AND substr(day, 1, 7)=?", (tenant_id, month))
        secs = (r["s"] or 0) if r else 0
        return {"conversations": (r["c"] or 0) if r else 0, "minutes": (secs + 59) // 60}

    def alert_once(self, tenant_id: str, level: int) -> bool:
        """True, если предупреждение этого уровня в этом месяце ещё не отправлялось (и отмечает его)."""
        month = now_utc().strftime("%Y-%m")
        cur = self.db.execute("INSERT OR IGNORE INTO usage_alerts (tenant_id, month, level, sent_at) VALUES (?,?,?,?)",
                              (tenant_id, month, level, now_utc().isoformat()))
        return cur.rowcount == 1

    def usage_last_days(self, tenant_id: str, days: int = 30) -> int:
        since = (now_utc().date() - timedelta(days=days)).isoformat()
        r = self.db.one("SELECT SUM(messages) AS m FROM usage WHERE tenant_id=? AND day>=?", (tenant_id, since))
        return (r["m"] or 0) if r else 0


def load_demo_config(path: str) -> dict:
    p = Path(path)
    if not p.is_absolute():
        p = BASE_DIR / p
    return json.loads(p.read_text(encoding="utf-8"))
