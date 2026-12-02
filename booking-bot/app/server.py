"""HTTP-сервер платформы: лендинг, регистрация, кабинет, публичный чат, вебхуки каналов и оплаты."""
from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import re
import logging
import secrets
import time
from collections import defaultdict, deque
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import parse_qsl, unquote, urlparse

import httpx
from fastapi import BackgroundTasks, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel

from . import billing, limits
from .agent import BookingAgent, Reply, Session, SessionManager
from .channels import sms, telegram, voice, whatsapp
from .config import WEEKDAYS, Business, ConfigError, Settings, load_settings
from .db import Database
from .i18n import LANDING_LANGS, LANG_LABELS, UI_LANGS, pick_lang, t
from .ad_landings import LANDINGS, landing_context, money
from . import gcal, importer, legal, locales
from .platform import EDITABLE, SECRET_KEYS, LazyClaude, PlatformConfig, mask
from .themes import THEMES, css_vars, get_theme
from .landing_texts import LANDING
from .mailer import Mailer, render_email
from .niches import COUNTRIES, NICHES
from .store import Store, normalize_phone
from .demo_salon import DEMO_SALON
from .tenants import Signer, SignupError, Tenant, TenantRepo, load_demo_config, now_utc

locales.install()  # подключить переводы de/nl/fi/fr/it/pt до первого запроса

log = logging.getLogger("booking-bot")
APP_DIR = Path(__file__).parent
COOKIE = "cb_session"
SESSION_TTL = 30 * 24 * 3600


class ChatIn(BaseModel):
    session_id: str
    message: str
    language: str | None = None


class RateLimiter:
    """Простое ограничение частоты в памяти: не больше `limit` событий за `window` секунд на ключ."""

    def __init__(self, limit: int, window: int):
        self.limit, self.window = limit, window
        self.hits: dict[str, deque] = defaultdict(deque)

    def allow(self, key: str) -> bool:
        now = time.time()
        q = self.hits[key]
        while q and q[0] < now - self.window:
            q.popleft()
        if len(q) >= self.limit:
            return False
        q.append(now)
        if len(self.hits) > 50_000:  # не даём словарю расти бесконечно
            self.hits.clear()
        return True


class Runtime:
    """Кэш «бизнес → (настройки, расписание, агент)»; пересобирается, когда владелец меняет настройки."""

    def __init__(self, db: Database, settings: Settings, client):
        self.db, self.settings, self.client = db, settings, client
        self._cache: dict[str, tuple[str, Business, Store, BookingAgent]] = {}

    def get(self, tenant: Tenant) -> tuple[Business, Store, BookingAgent]:
        hit = self._cache.get(tenant.id)
        if hit and hit[0] == tenant.updated_at:
            return hit[1], hit[2], hit[3]
        business = tenant.business()
        store = Store(business, self.db)
        if tenant.gcal_refresh_token and self.settings.google_client_id and self.settings.google_client_secret:
            store.calendar = gcal.GoogleCalendar(
                self.settings.google_client_id, self.settings.google_client_secret, tenant.gcal_refresh_token,
                tenant.gcal_calendar_id or "primary", {m.id: m.name for m in business.staff.values()})
        agent = BookingAgent(business, store, self.settings, client=self.client)
        self._cache[tenant.id] = (tenant.updated_at, business, store, agent)
        return business, store, agent


def create_app(settings: Settings | None = None, db: Database | None = None, client=None,
               mailer: Mailer | None = None) -> FastAPI:
    settings = settings or load_settings()
    mailer = mailer or Mailer()
    db = db or Database(settings.db_path)
    platform = PlatformConfig(db, settings)  # ключи и реквизиты, заданные оператором на сайте, поверх .env
    repo = TenantRepo(db, trial_days=int(settings.trial_days))
    signer = Signer.from_settings(settings.secret_key)
    if client is None:
        client = LazyClaude(settings)  # ключ можно поменять в /ops/platform без перезапуска
    runtime = Runtime(db, settings, client)
    sessions = SessionManager(int(settings.session_ttl_minutes))
    voice_jobs: dict[str, asyncio.Task] = {}
    templates = Jinja2Templates(directory=str(APP_DIR / "templates"))
    chat_limiter = RateLimiter(30, 300)
    auth_limiter = RateLimiter(10, 600)
    mail_limiter = RateLimiter(5, 3600)
    import_limiter = RateLimiter(10, 3600)  # импорт тратит запросы к Claude
    max_per_session = int(settings.max_messages_per_session)
    trial_daily_cap = int(settings.max_messages_per_day_trial)
    secure_cookies = not settings.insecure_cookies

    # демо-бизнес для лендинга (/b/demo)
    if settings.demo_config and not repo.get("demo"):
        try:
            repo.create(load_demo_config(settings.demo_config), niche="dental", slug="demo", plan="demo",
                        tenant_id="demo")
        except Exception as e:
            log.warning("demo tenant not created: %s", e)
    # демо-салон для лендингов парикмахерских и барбершопов (/b/demo-salon)
    if not repo.get("demo-salon"):
        try:
            repo.create(DEMO_SALON, niche="hair", ui_lang="es", slug="demo-salon", plan="demo", tenant_id="demo-salon")
        except Exception as e:
            log.warning("demo salon not created: %s", e)

    app = FastAPI(title="CitaFox", docs_url=None, redoc_url=None)
    app.mount("/static", StaticFiles(directory=str(APP_DIR / "static")), name="static")

    SOURCE_COOKIE = "cb_src"
    SOURCE_KEYS = ("utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content", "gclid")

    @app.middleware("http")
    async def remember_source(request: Request, call_next):
        """Запоминаем, с какой рекламы пришёл человек (utm-метки, gclid), чтобы записать это в бизнес при регистрации."""
        response = await call_next(request)
        q = request.query_params
        # рекламная метка — только если посетитель уже согласился на рекламные cookie (ePrivacy / RGPD);
        # при первом визите её ставит сам баннер в момент нажатия «Принять»
        if request.method == "GET" and request.cookies.get("cb_consent") == "granted" and any(k in q for k in SOURCE_KEYS):
            data = {k: q[k][:120] for k in SOURCE_KEYS if q.get(k)}
            data["page"] = request.url.path[:80]
            response.set_cookie(SOURCE_COOKIE, json.dumps(data, separators=(",", ":")), max_age=90 * 24 * 3600,
                                httponly=True, samesite="lax", secure=secure_cookies)
        return response

    def source_from(request: Request) -> str | None:
        raw = request.cookies.get(SOURCE_COOKIE)
        if raw:
            try:
                data = json.loads(unquote(raw))
                return " ".join(f"{k}={str(v)[:120]}" for k, v in data.items() if k in SOURCE_KEYS + ("page",))[:500]
            except (ValueError, AttributeError):
                return None
        ref = request.headers.get("referer", "")
        if "/l/" in ref:
            return "page=" + urlparse(ref).path[:80]
        return None
    app.state.repo, app.state.db, app.state.sessions, app.state.runtime = repo, db, sessions, runtime
    app.state.mailer = mailer

    def base_url(request: Request) -> str:
        return settings.public_base_url.rstrip("/") or str(request.base_url).rstrip("/")

    # ----------------------------------------------------------- helpers
    def ui_lang(request: Request, tenant: Tenant | None = None, allowed=UI_LANGS) -> str:
        return pick_lang([request.query_params.get("lang"), request.cookies.get("lang"),
                          tenant.ui_lang if tenant else None, request.headers.get("accept-language")],
                         allowed, default="en")

    def current(request: Request) -> tuple[dict, Tenant] | None:
        value = signer.unsign(request.cookies.get(COOKIE))
        if not value or ":" not in value:
            return None
        uid, version = value.rsplit(":", 1)
        user = repo.user(uid)
        # после смены пароля версия растёт — старые cookie на всех устройствах перестают работать
        if not user or str(user["session_version"]) != version:
            return None
        tenant = repo.get(user["tenant_id"])
        return (user, tenant) if tenant else None

    def require(request: Request) -> tuple[dict, Tenant]:
        cur = current(request)
        if not cur:
            raise HTTPException(303, headers={"Location": "/login"})
        return cur

    def csrf_token(user_id: str) -> str:
        return hmac.new(signer.key, f"csrf|{user_id}".encode(), hashlib.sha256).hexdigest()[:32]

    async def check_csrf(request: Request, user: dict) -> None:
        token = request.headers.get("x-csrf-token")
        if not token:
            form = await request.form()
            token = form.get("csrf")
        if not token or not hmac.compare_digest(str(token), csrf_token(user["id"])):
            raise HTTPException(403, "CSRF check failed")

    def render(request: Request, name: str, ctx: dict, lang: str, status: int = 200) -> HTMLResponse:
        base = {"request": request, "lang": lang, "t": lambda k, **kw: t(k, lang, **kw), "ui_langs": UI_LANGS,
                "lang_labels": LANG_LABELS, "ads_id": settings.google_ads_id,
                "conversion_label": settings.google_ads_conversion_label, "fire_conversion": False,
                "consent_banner": False, "legal_titles": legal.TITLES[lang if lang in legal.LEGAL_LANGS else ("es" if lang == "ca" else "en")],
                "chat_extra": locales.CHAT, "consent_extra": locales.CONSENT,
                "lt": lambda k: limits.text(k, lang), "usage_info": lambda tn: usage_info(tn, lang),
                "limit_line": lambda plan, cur: limits.limit_line(plan, cur, lang),
                "overage_note": lambda cur: limits.overage_note(cur, lang)}
        resp = templates.TemplateResponse(request, name, {**base, **ctx}, status_code=status)
        if request.query_params.get("lang") in UI_LANGS + LANDING_LANGS:
            resp.set_cookie("lang", request.query_params["lang"], max_age=365 * 24 * 3600, samesite="lax")
        return resp

    def is_operator(user: dict | None) -> bool:
        operators = {e.strip().lower() for e in settings.operator_emails.split(",") if e.strip()}
        return bool(user and user["email"] in operators and user["email_verified_at"])

    def usage_info(tenant: Tenant, lang: str) -> dict:
        """Использование за месяц для кабинета: разговоры и минуты против лимита тарифа, перерасход."""
        used = repo.month_usage(tenant.id)
        lim = limits.limits_for(tenant.plan, tenant.currency)
        info = {"limited": bool(lim), "conv": used["conversations"], "min": used["minutes"], "over_text": "",
                "upgrade": False}
        if not lim:
            return info
        pct = lambda a, b: min(100, a * 100 // b) if b else 0  # noqa: E731
        info.update(conv_lim=lim["conversations"], conv_pct=pct(used["conversations"], lim["conversations"]),
                    min_lim=lim["minutes"], min_pct=pct(used["minutes"], lim["minutes"]))
        extra_c, extra_m, total = limits.overage_cost(tenant.plan, tenant.currency, used["conversations"],
                                                      used["minutes"])
        if total:
            info["over_text"] = limits.text("usage_over", lang).format(
                c=extra_c, m=extra_m, sum=limits.money(total, tenant.currency, lang))
            prices = billing.plan_prices(tenant.currency)
            order = list(prices)
            nxt = order[order.index(tenant.plan) + 1] if tenant.plan in order[:-1] else None
            info["upgrade"] = bool(nxt and total >= prices[nxt] - prices[tenant.plan])
        return info

    def app_ctx(request: Request, user: dict, tenant: Tenant) -> dict:
        return {"user": user, "tenant": tenant, "csrf": csrf_token(user["id"]), "base": base_url(request),
                "chat_url": f"{base_url(request)}/b/{tenant.slug}", "path": request.url.path,
                "is_operator": is_operator(user), "flash": request.query_params.get("flash")}

    async def send_verify_email(request: Request, user: dict, tenant: Tenant) -> None:
        token = repo.create_token(user["id"], "verify", timedelta(days=3))
        subject, text, html = render_email("verify", tenant.ui_lang, f"{base_url(request)}/verify?token={token}",
                                           tenant.config.get("name", ""))
        await mailer.send(user["email"], subject, text, html)

    async def send_reset_email(request: Request, user: dict, lang: str) -> None:
        token = repo.create_token(user["id"], "reset", timedelta(hours=1))
        subject, text, html = render_email("reset", lang, f"{base_url(request)}/reset?token={token}")
        await mailer.send(user["email"], subject, text, html)

    def require_verified(user: dict, back: str) -> None:
        if not user["email_verified_at"]:
            raise HTTPException(303, headers={"Location": f"{back}?error=verify"})

    def set_login(resp: Response, user_id: str) -> Response:
        user = repo.user(user_id)
        resp.set_cookie(COOKIE, signer.sign(f"{user_id}:{user['session_version']}", SESSION_TTL), max_age=SESSION_TTL, httponly=True,
                        samesite="lax", secure=secure_cookies)
        return resp

    def client_ip(request: Request) -> str:
        fwd = request.headers.get("x-forwarded-for")
        return fwd.split(",")[0].strip() if fwd else (request.client.host if request.client else "?")

    async def notify_owner(tenant: Tenant, event: dict) -> None:
        """Уведомление владельцу о записи/отмене/просьбе перезвонить: в Telegram и/или на email."""
        lang = tenant.ui_lang
        if event["type"] in ("booking_created", "booking_cancelled"):
            b = event["booking"]
            head = t("notif_booking" if event["type"] == "booking_created" else "notif_cancel", lang)
            text = (f"{head}\n{b['start'][:16].replace('T', ' ')} · {b['service_name']}\n{b['staff_name']}\n"
                    f"{b['patient_name']} · {b['patient_phone']}" + (f"\n{b['notes']}" if b.get("notes") else "")
                    + f"\n{b['id']} · {b.get('channel') or ''}")
        elif event["type"] == "callback_requested":
            c = event["callback"]
            text = (f"{t('notif_callback', lang)}{' 🔴' if c.get('urgent') else ''}\n"
                    f"{c.get('patient_name') or ''} {c['patient_phone']}\n{c.get('reason', '')}")
        else:
            return
        if tenant.telegram_token and tenant.owner_tg_chat_id:
            await telegram.send_message(tenant.telegram_token, tenant.owner_tg_chat_id, text)
        if tenant.notify_email:
            owner = repo.owner_of(tenant.id)
            if owner and owner["email_verified_at"]:
                subject = text.split("\n", 1)[0] + " — " + str(tenant.config.get("name", ""))
                await mailer.send(owner["email"], subject, text + f"\n\n{settings.public_base_url.rstrip('/')}/app")

    async def usage_alert(tenant: Tenant, used: int, limit: int) -> None:
        """Одно письмо/сообщение владельцу за месяц на каждом пороге (80% и 100% лимита разговоров)."""
        pct = used * 100 // max(limit, 1)
        level = max((lv for lv in limits.WARN_LEVELS if pct >= lv), default=0)
        if not level or not repo.alert_once(tenant.id, level):
            return
        lang = tenant.ui_lang
        text = limits.text("alert_80", lang).format(
            pct=min(pct, 100), used=used, limit=limit,
            c=limits.money(limits.OVERAGE["conversation"], tenant.currency, lang))
        try:
            if tenant.telegram_token and tenant.owner_tg_chat_id:
                await telegram.send_message(tenant.telegram_token, tenant.owner_tg_chat_id, text)
            owner = repo.owner_of(tenant.id)
            if owner and owner["email_verified_at"]:
                await mailer.send(owner["email"], text.split(":", 1)[0] + f": {min(pct, 100)}%",
                                  text + f"\n\n{settings.public_base_url.rstrip('/')}/app/billing")
        except Exception:  # noqa: BLE001 — предупреждение не должно мешать разговору
            log.exception("usage alert failed for %s", tenant.id)

    async def handle_message(tenant: Tenant, session: Session, text: str) -> Reply:
        """Общая точка входа для всех текстовых каналов: проверки тарифа и лимитов, затем бот."""
        business, _, agent = runtime.get(tenant)
        lang = (session.language or (business.languages[0] if business.languages else "en"))
        if not tenant.active:
            return Reply(t("inactive_bot", lang), ended=True)
        session_turns = sum(1 for m in session.messages if m["role"] == "user"
                            and any(b.get("type") == "text" for b in m["content"] if isinstance(b, dict)))
        if session_turns >= max_per_session:
            return Reply(t("inactive_bot", lang), ended=True)
        used = repo.count_message(tenant.id)
        if tenant.plan == "trial" and used > trial_daily_cap:
            return Reply(t("inactive_bot", lang), ended=True)
        if not session.messages and session.channel != "voice":  # новый разговор: считаем по тарифу
            lim = limits.limits_for(tenant.plan, tenant.currency)
            month = repo.month_usage(tenant.id)["conversations"]
            if lim and month >= lim["conversations"] * limits.HARD_CAP_FACTOR:
                log.warning("Tenant %s hit the conversation hard cap (%s)", tenant.id, month)
                return Reply(t("inactive_bot", lang), ended=True)
            month = repo.count_conversation(tenant.id)
            if lim:
                await usage_alert(tenant, month, lim["conversations"])
        reply: Reply = await asyncio.to_thread(agent.reply, session, text[:2000])
        for ev in reply.events:
            await notify_owner(tenant, ev)
        return reply

    # ------------------------------------------------------------ basics
    @app.get("/health")
    def health():
        return {"ok": True}

    @app.get("/lang/{code}")
    def set_lang(code: str, request: Request):
        ref = request.headers.get("referer") or "/"
        target = urlparse(ref).path or "/"
        resp = RedirectResponse(target if target.startswith("/") else "/", status_code=303)
        if code in UI_LANGS + LANDING_LANGS:
            resp.set_cookie("lang", code, max_age=365 * 24 * 3600, samesite="lax")
        return resp

    @app.get("/", response_class=HTMLResponse)
    def landing(request: Request):
        lang = ui_lang(request, allowed=LANDING_LANGS)
        return render(request, "landing.html", {"L": LANDING, "landing_langs": LANDING_LANGS, "niches": NICHES,
                                                 "plan_prices": billing.plan_prices,
                                                 "logged_in": current(request) is not None, "consent_banner": True}, lang)

    @app.get("/l/{slug}", response_class=HTMLResponse)
    def ad_landing(slug: str, request: Request):
        ctx = landing_context(slug)
        if not ctx:
            raise HTTPException(404, "not found")
        # каталанцам регистрация на испанском (кабинета на каталанском пока нет)
        signup_lang = "es" if ctx["lang"] == "ca" else (ctx["lang"] if ctx["lang"] in UI_LANGS else "en")
        signup_url = f"/signup?niche={ctx['niche']}&lang={signup_lang}"
        # цены: свои для страны (США в долларах) или общие тарифы платформы
        prices = ctx.get("prices") or {k: v["price_eur"] for k, v in billing.PLANS.items()}
        currency = ctx.get("currency", "EUR")
        # главный тариф страницы: тот, где есть WhatsApp (в ЕС — «Бизнес», в США — уже базовый)
        main_plan = ctx.get("main_plan") or ("basic" if currency == "USD" else "pro")
        theme_key, theme = get_theme(request.query_params.get("theme") or settings.landing_theme)
        return templates.TemplateResponse(request, "ad_landing.html", {
            **ctx, "request": request, "base": base_url(request), "signup_url": signup_url,
            "main_plan": main_plan, "main_price": prices[main_plan],
            "prices": prices, "money": money, "demo_link": ctx.get("demo_link"),
            "ads_id": settings.google_ads_id, "conversion_label": "", "fire_conversion": False, "consent_banner": True,
            "legal_titles": legal.TITLES[ctx["lang"]], "theme_key": theme_key,
            "theme_light": css_vars(theme["light"]), "theme_dark": css_vars(theme["dark"]),
            "theme_color": theme["light"]["teal"],
            "limit_line": lambda plan, cur: limits.limit_line(plan, cur, ctx["lang"]),
            "overage_note": lambda cur: limits.overage_note(cur, ctx["lang"])})

    def legal_page(page: str, request: Request) -> HTMLResponse:
        lang = pick_lang([request.query_params.get("lang"), request.cookies.get("lang"),
                          request.headers.get("accept-language")], legal.LEGAL_LANGS, default="en")
        placeholder = legal.PLACEHOLDER.get(lang, legal.PLACEHOLDER["en"])
        company = {"name": settings.company_name or placeholder, "tax_id": settings.company_tax_id or placeholder,
                   "address": settings.company_address or placeholder, "email": settings.company_email or placeholder,
                   "country": settings.company_country or placeholder, "eu_rep": settings.company_eu_rep}
        draft = None if all([settings.company_name, settings.company_tax_id, settings.company_address,
                             settings.company_email]) else legal.DRAFT[lang]
        return templates.TemplateResponse(request, "legal.html", {
            "request": request, "lang": lang, "page": page, "page_title": legal.TITLES[lang][page],
            "titles": legal.TITLES[lang], "updated_label": legal.UPDATED[lang], "draft": draft,
            "body": legal.sections(lang, page, company), "subprocessors": legal.SUBPROCESSORS[lang],
            "cookies": legal.COOKIES[lang], "cookie_head": legal.COOKIE_HEAD[lang], "legal_langs": legal.LEGAL_LANGS})

    def _legal_route(page: str):
        def handler(request: Request) -> HTMLResponse:
            return legal_page(page, request)
        return handler

    for _page in legal.PAGES:
        app.add_api_route(f"/{_page}", _legal_route(_page), methods=["GET"], response_class=HTMLResponse,
                          name=f"legal_{_page}")

    # -------------------------------------------------------------- auth
    @app.get("/signup", response_class=HTMLResponse)
    def signup_page(request: Request):
        lang = ui_lang(request)
        accept = pick_lang([request.headers.get("accept-language")], list(COUNTRIES), "ES")
        niche = request.query_params.get("niche")
        form = {"niche": niche} if niche in NICHES else {}
        if request.query_params.get("plan") in billing.PLANS:
            form["plan"] = request.query_params["plan"]
        default_country = "ES" if accept not in COUNTRIES else accept
        # регион с главной (кнопка «$ США» или cookie) важнее языка браузера: от него зависят валюта и тарифы
        if request.query_params.get("region") == "us" and "US" in COUNTRIES:
            default_country = "US"
        return render(request, "signup.html", {"niches": NICHES, "countries": COUNTRIES, "error": None, "form": form,
                                                "default_country": default_country}, lang)

    @app.post("/signup", response_class=HTMLResponse)
    async def signup(request: Request, email: str = Form(""), password: str = Form(""), business_name: str = Form(""),
                     owner_name: str = Form(""), niche: str = Form("other"), country: str = Form("ES"),
                     client_langs: str = Form(""), plan: str = Form("")):
        lang = ui_lang(request)
        plan = plan if plan in billing.PLANS else ""
        form = {"email": email, "business_name": business_name, "owner_name": owner_name, "niche": niche,
                "country": country, "client_langs": client_langs, "plan": plan}
        ctx = {"niches": NICHES, "countries": COUNTRIES, "form": form, "default_country": country}
        if not auth_limiter.allow("signup:" + client_ip(request)):
            return render(request, "signup.html", {**ctx, "error": t("err_rate", lang)}, lang, 429)
        langs = [x.strip().lower()[:2] for x in client_langs.replace(";", ",").split(",") if x.strip()]
        try:
            source = " ".join(x for x in (source_from(request), f"plan={plan}" if plan else "") if x) or None
            tenant, user_id = repo.signup(email, password, business_name, niche, country, langs, owner_name, lang,
                                          source=source)
        except SignupError as e:
            return render(request, "signup.html", {**ctx, "error": t(f"err_{e}", lang)}, lang, 400)
        log.info("signup tenant=%s niche=%s country=%s", tenant.id, niche, country)
        if settings.skip_email_verification:
            repo.mark_verified(user_id)  # тестовый режим без почты
        else:
            await send_verify_email(request, repo.user(user_id), tenant)
        return set_login(RedirectResponse("/app/settings?welcome=1", status_code=303), user_id)

    @app.get("/login", response_class=HTMLResponse)
    def login_page(request: Request):
        lang = ui_lang(request)
        q = request.query_params
        notice = t("reset_done", lang) if q.get("reset") == "1" else (t("verify_ok", lang) if q.get("verified") == "1" else None)
        return render(request, "login.html", {"error": None, "email": "", "notice": notice}, lang)

    @app.post("/login", response_class=HTMLResponse)
    async def login(request: Request, email: str = Form(""), password: str = Form("")):
        lang = ui_lang(request)
        if not auth_limiter.allow("login:" + client_ip(request)):
            return render(request, "login.html", {"error": t("err_rate", lang), "email": email, "notice": None}, lang, 429)
        user_id = await asyncio.to_thread(repo.login, email, password)
        if not user_id:
            return render(request, "login.html", {"error": t("err_login", lang), "email": email, "notice": None}, lang, 400)
        return set_login(RedirectResponse("/app", status_code=303), user_id)

    @app.post("/logout")
    async def logout(request: Request):
        cur = current(request)
        if cur:
            await check_csrf(request, cur[0])
        resp = RedirectResponse("/", status_code=303)
        resp.delete_cookie(COOKIE)
        return resp

    # ------------------------------------------------ email verification
    @app.get("/verify")
    def verify_email(request: Request, token: str = ""):
        user_id = repo.consume_token(token, "verify")
        if not user_id:
            lang = ui_lang(request)
            return render(request, "message.html", {"title": t("forgot_title", lang), "text": t("link_invalid", lang),
                                                     "kind": "err"}, lang, 400)
        repo.mark_verified(user_id)
        cur = current(request)
        return RedirectResponse("/app?flash=verified" if cur else "/login?verified=1", status_code=303)

    @app.post("/app/verify/resend")
    async def resend_verify(request: Request):
        user, tenant = require(request)
        await check_csrf(request, user)
        if not user["email_verified_at"] and mail_limiter.allow("verify:" + user["id"]):
            await send_verify_email(request, user, tenant)
        return RedirectResponse("/app?flash=resent", status_code=303)

    # ---------------------------------------------------- password reset
    @app.get("/forgot", response_class=HTMLResponse)
    def forgot_page(request: Request):
        return render(request, "forgot.html", {"sent": False, "error": None}, ui_lang(request))

    @app.post("/forgot", response_class=HTMLResponse)
    async def forgot(request: Request, email: str = Form("")):
        lang = ui_lang(request)
        if not auth_limiter.allow("forgot:" + client_ip(request)):
            return render(request, "forgot.html", {"sent": False, "error": t("err_rate", lang)}, lang, 429)
        user = repo.user_by_email(email)
        if user and mail_limiter.allow("reset:" + user["id"]):
            tenant = repo.get(user["tenant_id"])
            await send_reset_email(request, user, tenant.ui_lang if tenant else lang)
        # одинаковый ответ, есть такой email или нет — чтобы нельзя было перебирать адреса
        return render(request, "forgot.html", {"sent": True, "error": None}, lang)

    @app.get("/reset", response_class=HTMLResponse)
    def reset_page(request: Request, token: str = ""):
        lang = ui_lang(request)
        if not repo.peek_token(token, "reset"):
            return render(request, "message.html", {"title": t("forgot_title", lang), "text": t("link_invalid", lang),
                                                     "kind": "err", "link": "/forgot"}, lang, 400)
        return render(request, "reset.html", {"token": token, "error": None}, lang)

    @app.post("/reset", response_class=HTMLResponse)
    async def reset(request: Request, token: str = Form(""), password: str = Form("")):
        lang = ui_lang(request)
        if len(password) < 8:
            return render(request, "reset.html", {"token": token, "error": t("err_password", lang)}, lang, 400)
        user_id = repo.consume_token(token, "reset")
        if not user_id:
            return render(request, "message.html", {"title": t("forgot_title", lang), "text": t("link_invalid", lang),
                                                     "kind": "err", "link": "/forgot"}, lang, 400)
        repo.set_password(user_id, password)
        repo.mark_verified(user_id)  # ссылка пришла на почту — значит, адрес настоящий
        resp = RedirectResponse("/login?reset=1", status_code=303)
        resp.delete_cookie(COOKIE)
        return resp

    # --------------------------------------------------------- dashboard
    def fmt_dt(value: str, business: Business) -> str:
        try:
            return datetime.fromisoformat(value).astimezone(business.tz).strftime("%d.%m %H:%M")
        except Exception:
            return value

    @app.get("/app", response_class=HTMLResponse)
    def dashboard(request: Request):
        user, tenant = require(request)
        lang = ui_lang(request, tenant)
        business, store, _ = runtime.get(tenant)
        bookings = store.list_bookings(limit=100)
        callbacks = store.list_callbacks()
        for b in bookings:
            b["when"] = fmt_dt(b["start"], business)
        for c in callbacks:
            c["when"] = fmt_dt(c["created_at"], business)
        return render(request, "dashboard.html", {**app_ctx(request, user, tenant), "bookings": bookings,
                                                   "callbacks": callbacks, "stats": store.stats(),
                                                   "messages_30": repo.usage_last_days(tenant.id)}, lang)

    @app.post("/app/bookings/{booking_id}/cancel")
    async def owner_cancel(booking_id: str, request: Request):
        user, tenant = require(request)
        await check_csrf(request, user)
        runtime.get(tenant)[1].owner_cancel(booking_id)
        return RedirectResponse("/app", status_code=303)

    @app.post("/app/callbacks/{cb_id}/done")
    async def callback_done(cb_id: str, request: Request):
        user, tenant = require(request)
        await check_csrf(request, user)
        runtime.get(tenant)[1].close_callback(cb_id)
        return RedirectResponse("/app", status_code=303)

    # ---------------------------------------------------------- settings
    @app.get("/app/settings", response_class=HTMLResponse)
    def settings_page(request: Request):
        user, tenant = require(request)
        lang = ui_lang(request, tenant)
        return render(request, "settings.html", {**app_ctx(request, user, tenant), "weekdays": WEEKDAYS,
                                                  "welcome": request.query_params.get("welcome") == "1",
                                                  "fire_conversion": request.query_params.get("welcome") == "1",
                                                  "config_json": json.dumps(tenant.config, ensure_ascii=False)}, lang)

    @app.post("/api/app/config")
    async def save_config(request: Request):
        user, tenant = require(request)
        await check_csrf(request, user)
        lang = ui_lang(request, tenant)
        try:
            body = await request.json()
            raw = body["config"]
        except Exception:
            return JSONResponse({"ok": False, "error": "bad json"}, 400)
        raw.pop("id", None)
        try:
            repo.update_config(tenant.id, raw)
            if body.get("slug") and body["slug"] != tenant.slug:
                repo.set(tenant.id, slug=body["slug"])
            if body.get("ui_lang") in UI_LANGS:
                repo.set(tenant.id, ui_lang=body["ui_lang"])
        except ConfigError as e:
            msg = str(e)
            if msg == "slug":
                msg = {"ru": "Этот адрес занят", "en": "This address is taken", "es": "Esta dirección está ocupada",
                       **locales.ADDRESS_TAKEN}.get(lang, "This address is taken")
            return JSONResponse({"ok": False, "error": msg}, 400)
        return {"ok": True, "slug": repo.get(tenant.id).slug}

    @app.post("/api/app/import")
    async def import_data(request: Request, kind: str = Form(""), url: str = Form(""), text: str = Form(""),
                          file: UploadFile | None = File(None)):
        """Быстрый старт: найти услуги, цены, контакты и ответы в сайте, фото/PDF прайса или тексте.
        Ничего не сохраняет — только возвращает предложение для проверки владельцем."""
        user, tenant = require(request)
        await check_csrf(request, user)
        lang = ui_lang(request, tenant)

        def fail(code: str, status: int = 400):
            return JSONResponse({"ok": False, "error": t(f"imp_err_{code}", lang)}, status)

        if not import_limiter.allow("import:" + tenant.id):
            return fail("rate", 429)
        try:
            if kind == "url":
                if not url.strip():
                    return fail("empty")
                ctype, data = await importer.fetch_url(url)
                if ctype == importer.PDF_TYPE:
                    content = importer.build_content("pdf", data)
                elif ctype in importer.IMAGE_TYPES:
                    content = importer.build_content("image", data, ctype)
                else:
                    page = importer.html_to_text(data.decode("utf-8", "replace")) if "html" in ctype or not ctype \
                        else data.decode("utf-8", "replace")
                    if len(page.strip()) < 40:
                        return fail("empty")
                    content = importer.build_content("text", f"Website: {url}\n\n{page}")
            elif kind == "file":
                if not file:
                    return fail("empty")
                data = await file.read(importer.MAX_FILE_BYTES + 1)
                if len(data) > importer.MAX_FILE_BYTES:
                    return fail("too_big")
                ctype = (file.content_type or "").lower()
                if ctype in importer.IMAGE_TYPES:
                    content = importer.build_content("image", data, ctype)
                elif ctype == importer.PDF_TYPE:
                    content = importer.build_content("pdf", data)
                else:
                    return fail("bad_type")
            elif kind == "text":
                if len(text.strip()) < 20:
                    return fail("empty")
                content = importer.build_content("text", text)
            else:
                return fail("empty")
            business = runtime.get(tenant)[0]
            result = await asyncio.to_thread(importer.extract, client, settings.model, content, lang,
                                             business.business_type, business.currency)
        except importer.ImportError_ as e:
            return fail(e.code)
        except Exception:
            log.exception("import failed for %s", tenant.id)
            return fail("failed", 502)
        log.info("import tenant=%s kind=%s services=%d faq=%d", tenant.id, kind, len(result["services"]), len(result["faq"]))
        return {"ok": True, "result": result}

    # ---------------------------------------------------------- channels
    @app.get("/app/channels", response_class=HTMLResponse)
    def channels_page(request: Request):
        user, tenant = require(request)
        lang = ui_lang(request, tenant)
        return render(request, "channels.html", {**app_ctx(request, user, tenant),
                                                  "error": request.query_params.get("error"),
                                                  "gcal_ready": bool(settings.google_client_id and settings.google_client_secret),
                                                  "has_base": bool(settings.public_base_url)}, lang)

    # ------------------------------------------------- Google Календарь
    def gcal_redirect_uri(request: Request) -> str:
        return base_url(request) + "/oauth/google/callback"

    @app.post("/app/calendar/google/connect")
    async def gcal_connect(request: Request):
        user, tenant = require(request)
        await check_csrf(request, user)
        if not (settings.google_client_id and settings.google_client_secret):
            return RedirectResponse("/app/channels?error=gcal_off", status_code=303)
        state = signer.sign(f"gcal:{tenant.id}:{user['id']}", 900)
        return RedirectResponse(gcal.auth_url(settings.google_client_id, gcal_redirect_uri(request), state),
                                status_code=303)

    @app.get("/oauth/google/callback")
    async def gcal_callback(request: Request):
        user, tenant = require(request)
        state = signer.unsign(request.query_params.get("state"))
        if state != f"gcal:{tenant.id}:{user['id']}" or not request.query_params.get("code"):
            return RedirectResponse("/app/channels?error=gcal", status_code=303)
        try:
            refresh, email = await asyncio.to_thread(
                gcal.exchange_code, settings.google_client_id, settings.google_client_secret,
                request.query_params["code"], gcal_redirect_uri(request))
        except (gcal.GoogleError, httpx.HTTPError) as e:
            log.warning("Google OAuth failed for %s: %s", tenant.id, e)
            return RedirectResponse("/app/channels?error=gcal", status_code=303)
        repo.set(tenant.id, gcal_refresh_token=refresh, gcal_email=email, gcal_calendar_id="primary")
        return RedirectResponse("/app/channels#calendar", status_code=303)

    @app.post("/app/calendar/google/disconnect")
    async def gcal_disconnect(request: Request):
        user, tenant = require(request)
        await check_csrf(request, user)
        if tenant.gcal_refresh_token:
            await asyncio.to_thread(gcal.revoke, tenant.gcal_refresh_token)
        repo.set(tenant.id, gcal_refresh_token=None, gcal_email=None, gcal_calendar_id=None)
        return RedirectResponse("/app/channels#calendar", status_code=303)

    @app.post("/app/channels/telegram")
    async def connect_telegram(request: Request, token: str = Form("")):
        user, tenant = require(request)
        await check_csrf(request, user)
        require_verified(user, "/app/channels")
        if not settings.public_base_url:
            return RedirectResponse("/app/channels?error=base", status_code=303)
        secret = secrets.token_urlsafe(24)
        url = f"{settings.public_base_url.rstrip('/')}/webhooks/telegram/{tenant.id}"
        try:
            username = await telegram.connect(token, url, secret)
        except Exception as e:
            log.warning("telegram connect failed for %s: %s", tenant.id, e)
            return RedirectResponse("/app/channels?error=tg", status_code=303)
        if tenant.telegram_token and tenant.telegram_token != token.strip():
            await telegram.disconnect(tenant.telegram_token)
        repo.set(tenant.id, telegram_token=token.strip(), telegram_secret=secret, telegram_username=username,
                 owner_tg_chat_id=None)
        return RedirectResponse("/app/channels", status_code=303)

    @app.post("/app/channels/telegram/disconnect")
    async def disconnect_telegram(request: Request):
        user, tenant = require(request)
        await check_csrf(request, user)
        if tenant.telegram_token:
            await telegram.disconnect(tenant.telegram_token)
        repo.set(tenant.id, telegram_token=None, telegram_secret=None, telegram_username=None, owner_tg_chat_id=None)
        return RedirectResponse("/app/channels", status_code=303)

    @app.post("/app/channels/email-notify")
    async def toggle_email_notify(request: Request, on: str = Form("")):
        user, tenant = require(request)
        await check_csrf(request, user)
        repo.set(tenant.id, notify_email=1 if on == "1" else 0)
        return RedirectResponse("/app/channels", status_code=303)

    # ----------------------------------------------------------- billing
    def price_for(plan: str, currency: str = "EUR") -> str:
        if currency == "USD":
            return {"basic": settings.stripe_price_basic_usd, "pro": settings.stripe_price_pro_usd,
                    "voice": settings.stripe_price_voice_usd}.get(plan, "")
        return {"basic": settings.stripe_price_basic, "pro": settings.stripe_price_pro,
                "voice": settings.stripe_price_voice}.get(plan, "")

    def wanted_plan(tenant: Tenant) -> str | None:
        """Тариф, который владелец выбрал на рекламной странице до регистрации."""
        m = re.search(r"(?:^| )plan=(\w+)", tenant.source or "")
        return m.group(1) if m and m.group(1) in billing.PLANS else None

    @app.get("/app/billing", response_class=HTMLResponse)
    def billing_page(request: Request):
        user, tenant = require(request)
        lang = ui_lang(request, tenant)
        return render(request, "billing.html", {**app_ctx(request, user, tenant),
                                                 "prices": billing.plan_prices(tenant.currency),
                                                 "money": money, "currency": tenant.currency,
                                                 "stripe_ready": bool(settings.stripe_secret_key),
                                                 "wanted_plan": wanted_plan(tenant),
                                                 "paid": request.query_params.get("paid") == "1",
                                                 "error": request.query_params.get("error")}, lang)

    @app.post("/app/billing/checkout")
    async def checkout(request: Request, plan: str = Form("")):
        user, tenant = require(request)
        await check_csrf(request, user)
        require_verified(user, "/app/billing")
        price = price_for(plan, tenant.currency)
        if not settings.stripe_secret_key or not price:
            return RedirectResponse("/app/billing", status_code=303)
        url = await billing.create_checkout(settings.stripe_secret_key, price, plan, tenant.id, user["email"],
                                            f"{base_url(request)}/app/billing?paid=1",
                                            f"{base_url(request)}/app/billing", tenant.stripe_customer_id)
        return RedirectResponse(url, status_code=303)

    @app.post("/app/billing/portal")
    async def portal(request: Request):
        user, tenant = require(request)
        await check_csrf(request, user)
        if not settings.stripe_secret_key or not tenant.stripe_customer_id:
            return RedirectResponse("/app/billing", status_code=303)
        url = await billing.create_portal(settings.stripe_secret_key, tenant.stripe_customer_id,
                                          f"{base_url(request)}/app/billing")
        return RedirectResponse(url, status_code=303)

    @app.post("/webhooks/stripe")
    async def stripe_webhook(request: Request):
        if not settings.stripe_webhook_secret:
            raise HTTPException(503, "stripe not configured")
        try:
            event = billing.verify_webhook(await request.body(), request.headers.get("stripe-signature"),
                                           settings.stripe_webhook_secret)
        except billing.BillingError as e:
            raise HTTPException(400, str(e))
        obj = event.get("data", {}).get("object", {})
        etype = event.get("type")
        if etype == "checkout.session.completed":
            tid = obj.get("client_reference_id") or (obj.get("metadata") or {}).get("tenant_id")
            plan = (obj.get("metadata") or {}).get("plan", "basic")
            if tid and repo.get(tid) and plan in billing.PLANS:
                repo.set(tid, plan=plan, stripe_customer_id=obj.get("customer"),
                         stripe_subscription_id=obj.get("subscription"))
        elif etype in ("customer.subscription.updated", "customer.subscription.deleted"):
            tid = (obj.get("metadata") or {}).get("tenant_id")
            tenant = repo.get(tid) if tid else None
            if tenant:
                status = obj.get("status")
                if etype.endswith("deleted") or status in ("canceled", "unpaid", "incomplete_expired"):
                    repo.set(tenant.id, plan="expired")
                elif status in ("active", "trialing"):
                    plan = (obj.get("metadata") or {}).get("plan")
                    if plan in billing.PLANS:
                        repo.set(tenant.id, plan=plan)
        return {"ok": True}

    # ------------------------------------------------- first-time setup
    def setup_open(token: str) -> bool:
        return bool(settings.setup_token) and not platform.setup_done and \
            hmac.compare_digest(token.encode(), settings.setup_token.encode())

    @app.get("/setup", response_class=HTMLResponse)
    def setup_page(request: Request, token: str = ""):
        if not setup_open(token):
            raise HTTPException(404, "not found")
        return render(request, "setup.html", {"token": token, "error": None, "email": ""}, "ru")

    @app.post("/setup", response_class=HTMLResponse)
    async def setup_submit(request: Request, token: str = Form(""), email: str = Form(""), password: str = Form(""),
                           anthropic_api_key: str = Form("")):
        if not auth_limiter.allow("setup:" + client_ip(request)):
            raise HTTPException(429, "too many attempts")
        if not setup_open(token):
            raise HTTPException(404, "not found")
        existing = repo.user_by_email(email)
        if existing:
            user_id = await asyncio.to_thread(repo.login, email, password)
            if not user_id:
                return render(request, "setup.html", {"token": token, "email": email,
                                                       "error": "Этот email уже есть, пароль не подошёл."}, "ru", 400)
        else:
            try:
                _, user_id = repo.signup(email, password, "CitaFox", "other", "ES", ["es", "en", "ru"], "", "ru")
            except SignupError as e:
                msg = {"email": "Проверьте email.", "password": "Пароль — минимум 8 символов."}.get(str(e), "Ошибка.")
                return render(request, "setup.html", {"token": token, "email": email, "error": msg}, "ru", 400)
        repo.mark_verified(user_id)
        platform.add_operator(email.strip())
        if anthropic_api_key.strip():
            platform.set("anthropic_api_key", anthropic_api_key)
        platform.set("setup_done", "1")  # ссылка больше не работает
        repo.log_ops(email.strip().lower(), None, "setup", "first operator")
        return set_login(RedirectResponse("/ops/platform?flash=setup", status_code=303), user_id)

    # ---------------------------------------------------------- operator
    def require_operator(request: Request) -> tuple[dict, Tenant]:
        user, tenant = require(request)
        if not is_operator(user):
            raise HTTPException(404, "not found")  # не выдаём, что панель существует
        return user, tenant

    @app.get("/ops", response_class=HTMLResponse)
    def ops_home(request: Request, q: str = "", plan: str = ""):
        user, tenant = require_operator(request)
        lang = ui_lang(request, tenant)
        return render(request, "ops.html", {**app_ctx(request, user, tenant), "stats": repo.platform_stats(),
                                             "rows": repo.list_for_ops(q, plan), "q": q, "plan_filter": plan,
                                             "plans": ["trial", "basic", "pro", "voice", "expired", "demo"],
                                             "log": repo.ops_log(limit=20)}, lang)

    def check_claude_key() -> str:
        """Короткий запрос к Claude с текущим ключом: 'ok' или текст ошибки."""
        try:
            client.models.list(limit=1)
            return "ok"
        except AttributeError:
            return "ok"  # тестовый клиент
        except Exception as e:  # noqa: BLE001 — показываем оператору как есть
            return f"{type(e).__name__}: {e}"[:200]

    def platform_ctx(request: Request, user: dict, tenant: Tenant, claude_status: str | None = None) -> dict:
        values = {k: getattr(settings, k, "") for k in EDITABLE}
        return {**app_ctx(request, user, tenant), "values": values, "secret_keys": SECRET_KEYS,
                "masked": {k: mask(values[k]) for k in SECRET_KEYS if k in values},
                "claude_status": claude_status, "base_url": base_url(request)}

    @app.get("/ops/platform", response_class=HTMLResponse)
    def ops_platform(request: Request):
        user, tenant = require_operator(request)
        return render(request, "ops_platform.html", platform_ctx(request, user, tenant), ui_lang(request, tenant))

    @app.post("/ops/platform", response_class=HTMLResponse)
    async def ops_platform_save(request: Request):
        user, tenant = require_operator(request)
        await check_csrf(request, user)
        form = await request.form()
        changed = []
        for key in EDITABLE:
            if key not in form:
                continue
            value = str(form.get(key, "")).strip()[:2000]
            if key in SECRET_KEYS and not value:
                continue  # пустое поле секрета = оставить как было
            if key == "operator_emails" and user["email"] not in [e.strip().lower() for e in value.split(",")]:
                value = ",".join([user["email"]] + [e for e in value.split(",") if e.strip()])  # себя не удалить
            if value != getattr(settings, key, ""):
                platform.set(key, value)
                changed.append(key)
        if changed:
            repo.log_ops(user["email"], None, "platform", ", ".join(changed))
        status = await asyncio.to_thread(check_claude_key) if "anthropic_api_key" in changed else None
        return render(request, "ops_platform.html", platform_ctx(request, user, tenant, status),
                      ui_lang(request, tenant))

    @app.get("/ops/t/{tenant_id}", response_class=HTMLResponse)
    def ops_tenant(tenant_id: str, request: Request):
        user, own = require_operator(request)
        target = repo.get(tenant_id)
        if not target:
            raise HTTPException(404, "not found")
        lang = ui_lang(request, own)
        _, store, _ = runtime.get(target)
        return render(request, "ops_tenant.html", {**app_ctx(request, user, own), "target": target,
                                                    "owner": repo.owner_of(target.id), "stats": store.stats(),
                                                    "messages_30": repo.usage_last_days(target.id),
                                                    "plans": ["trial", "basic", "pro", "voice", "expired", "demo"],
                                                    "log": repo.ops_log(target.id),
                                                    "error": request.query_params.get("error")}, lang)

    @app.post("/ops/t/{tenant_id}/plan")
    async def ops_set_plan(tenant_id: str, request: Request, plan: str = Form(""), extend_days: str = Form("")):
        user, _ = require_operator(request)
        await check_csrf(request, user)
        target = repo.get(tenant_id)
        if not target:
            raise HTTPException(404, "not found")
        fields: dict = {}
        if plan in ("trial", "basic", "pro", "voice", "expired", "demo") and plan != target.plan:
            fields["plan"] = plan
        try:
            days = max(0, min(365, int(extend_days or 0)))
        except ValueError:
            days = 0
        if days:
            # продлеваем от конца текущего пробного периода, а если он уже прошёл — от сегодня
            current_end = datetime.fromisoformat(target.trial_ends_at) if target.trial_ends_at else None
            start = current_end if current_end and current_end > now_utc() else now_utc()
            fields["trial_ends_at"] = (start + timedelta(days=days)).isoformat()
            if "plan" not in fields and target.plan == "expired":
                fields["plan"] = "trial"
        if fields:
            repo.set(tenant_id, **fields)
            repo.log_ops(user["email"], tenant_id, "plan", json.dumps(fields, ensure_ascii=False))
        return RedirectResponse(f"/ops/t/{tenant_id}?flash=saved", status_code=303)

    @app.post("/ops/t/{tenant_id}/numbers")
    async def ops_set_numbers(tenant_id: str, request: Request, wa_phone_number_id: str = Form(""),
                              voice_number: str = Form("")):
        user, _ = require_operator(request)
        await check_csrf(request, user)
        if not repo.get(tenant_id):
            raise HTTPException(404, "not found")
        wa = wa_phone_number_id.strip() or None
        vn = normalize_phone(voice_number) if voice_number.strip() else None
        for field, value, finder in (("wa", wa, repo.by_wa_phone_id), ("voice", vn, repo.by_voice_number)):
            other = finder(value) if value else None
            if other and other.id != tenant_id:
                return RedirectResponse(f"/ops/t/{tenant_id}?error=taken", status_code=303)
        repo.set(tenant_id, wa_phone_number_id=wa, voice_number=vn)
        repo.log_ops(user["email"], tenant_id, "numbers", f"wa={wa} voice={vn}")
        return RedirectResponse(f"/ops/t/{tenant_id}?flash=saved", status_code=303)

    @app.post("/ops/t/{tenant_id}/owner")
    async def ops_owner_action(tenant_id: str, request: Request, action: str = Form("")):
        user, _ = require_operator(request)
        await check_csrf(request, user)
        owner = repo.owner_of(tenant_id)
        target = repo.get(tenant_id)
        if not owner or not target:
            raise HTTPException(404, "not found")
        if action == "reset":
            await send_reset_email(request, owner, target.ui_lang)
        elif action == "verify":
            repo.mark_verified(owner["id"])
        else:
            raise HTTPException(400, "unknown action")
        repo.log_ops(user["email"], tenant_id, f"owner_{action}", owner["email"])
        return RedirectResponse(f"/ops/t/{tenant_id}?flash=saved", status_code=303)

    # ------------------------------------------------------- public chat
    def tenant_or_404(slug: str) -> Tenant:
        tenant = repo.by_slug(slug)
        if not tenant:
            raise HTTPException(404, "not found")
        return tenant

    @app.get("/b/{slug}", response_class=HTMLResponse)
    def chat_page(slug: str, request: Request):
        tenant = tenant_or_404(slug)
        business = runtime.get(tenant)[0]
        return templates.TemplateResponse(request, "chat.html", {
            "chat_extra": locales.CHAT,
            "request": request, "business": business, "slug": tenant.slug,
            "embed": request.query_params.get("embed") == "1",
            "languages": [(code, LANG_LABELS.get(code, code.upper())) for code in business.languages],
        })

    @app.post("/api/b/{slug}/chat")
    async def chat(slug: str, body: ChatIn, request: Request):
        tenant = tenant_or_404(slug)
        if not body.message.strip():
            raise HTTPException(400, "empty message")
        if not chat_limiter.allow("chat:" + client_ip(request)):
            raise HTTPException(429, "too many messages")
        session = sessions.get(f"web:{tenant.id}:{body.session_id[:64]}", "web", language=body.language)
        if not session.messages:
            session.greeting = "(The web chat already showed a short welcome message from the virtual assistant.)"
        reply = await handle_message(tenant, session, body.message)
        return {"reply": reply.text, "ended": reply.ended, "events": reply.events}

    @app.get("/widget.js")
    def widget_js(b: str, request: Request):
        tenant = tenant_or_404(b)
        js = (APP_DIR / "static" / "widget.js").read_text(encoding="utf-8")
        js = js.replace("__CHAT_URL__", f"{base_url(request)}/b/{tenant.slug}?embed=1")
        return Response(js, media_type="application/javascript", headers={"Cache-Control": "public, max-age=300"})

    # ---------------------------------------------------------- telegram
    @app.post("/webhooks/telegram/{tenant_id}")
    async def telegram_webhook(tenant_id: str, request: Request, background: BackgroundTasks):
        tenant = repo.get(tenant_id)
        secret = request.headers.get("x-telegram-bot-api-secret-token", "")
        if not tenant or not tenant.telegram_secret or not hmac.compare_digest(secret, tenant.telegram_secret):
            raise HTTPException(403, "bad secret")
        msg = telegram.parse_update(await request.json())
        if msg:
            background.add_task(handle_telegram, tenant, msg)
        return {"ok": True}

    async def handle_telegram(tenant: Tenant, msg: dict) -> None:
        token, chat_id, text = tenant.telegram_token, msg["chat_id"], (msg["text"] or "").strip()
        if not token:
            return
        # привязка владельца для уведомлений: /start owner_CODE
        if text.startswith("/start owner_") or text.startswith("/owner "):
            code = text.split("owner_", 1)[-1] if "owner_" in text else text.split(" ", 1)[-1]
            if tenant.owner_link_code and hmac.compare_digest(code.strip().upper(), tenant.owner_link_code):
                repo.set(tenant.id, owner_tg_chat_id=str(chat_id))
                await telegram.send_message(token, chat_id, t("notif_linked", tenant.ui_lang))
                return
        if text.startswith("/start"):
            text = "Hello" if not msg.get("first_name") else f"Hello, I'm {msg['first_name']}"
        if not text and not msg.get("phone"):
            return
        session = sessions.get(f"tg:{tenant.id}:{chat_id}", "telegram",
                               caller_phone=msg.get("phone") or None)
        if msg.get("phone") and not session.caller_phone:
            session.caller_phone = normalize_phone(msg["phone"])
        await telegram.send_typing(token, chat_id)
        reply = await handle_message(tenant, session, text or "(shared contact)")
        await telegram.send_message(token, chat_id, reply.text)

    # ---------------------------------------------------------- whatsapp
    @app.get("/webhooks/whatsapp")
    def wa_verify(request: Request):
        q = request.query_params
        if q.get("hub.mode") == "subscribe" and settings.whatsapp_verify_token and \
                secrets.compare_digest(q.get("hub.verify_token", ""), settings.whatsapp_verify_token):
            return PlainTextResponse(q.get("hub.challenge", ""))
        raise HTTPException(403, "verification failed")

    @app.post("/webhooks/whatsapp")
    async def wa_incoming(request: Request, background: BackgroundTasks):
        raw = await request.body()
        if settings.whatsapp_app_secret and not whatsapp.valid_signature(
                settings.whatsapp_app_secret, raw, request.headers.get("x-hub-signature-256")):
            raise HTTPException(403, "bad signature")
        try:
            payload = json.loads(raw)
        except ValueError:
            raise HTTPException(400, "bad json")
        for msg in whatsapp.extract_messages(payload):
            tenant = repo.by_wa_phone_id(msg.get("phone_number_id") or "")
            if tenant:
                background.add_task(handle_wa_message, tenant, msg)
            else:
                log.warning("WhatsApp message for unknown phone_number_id %s", msg.get("phone_number_id"))
        return JSONResponse({"ok": True})  # Meta ждёт быстрый 200

    async def handle_wa_message(tenant: Tenant, msg: dict) -> None:
        to, pid = msg["from"], msg["phone_number_id"]
        business = runtime.get(tenant)[0]
        if not msg.get("text"):
            lang = business.languages[0] if business.languages else "en"
            await whatsapp.send_text(settings.whatsapp_token, pid, to,
                                     whatsapp.NON_TEXT_REPLY.get(lang, whatsapp.NON_TEXT_REPLY["en"]))
            return
        if tenant.plan == "basic":  # WhatsApp входит в тариф «Бизнес» и выше
            await whatsapp.send_text(settings.whatsapp_token, pid, to, t("inactive_bot", "en"))
            return
        session = sessions.get(f"wa:{tenant.id}:{to}", "whatsapp", caller_phone=to)
        reply = await handle_message(tenant, session, msg["text"])
        await whatsapp.send_text(settings.whatsapp_token, pid, to, reply.text)

    # --------------------------------------------------------------- sms
    @app.post("/webhooks/sms")
    async def sms_incoming(request: Request, background: BackgroundTasks):
        """Входящее SMS на номер бизнеса (тот же, что для звонков). Отвечаем отдельным запросом к Twilio."""
        params = await twilio_params(request)
        empty = xml('<?xml version="1.0" encoding="UTF-8"?><Response/>')
        tenant = repo.by_voice_number(normalize_phone(params.get("To", "")))
        body = (params.get("Body") or "").strip()
        if not tenant or not body or sms.is_keyword(body):
            return empty  # STOP/HELP обрабатывает сам Twilio
        background.add_task(handle_sms, tenant, params.get("From", ""), params.get("To", ""), body)
        return empty

    async def handle_sms(tenant: Tenant, from_: str, to: str, body: str) -> None:
        session = sessions.get(f"sms:{tenant.id}:{normalize_phone(from_)}", "sms", caller_phone=from_)
        reply = await handle_message(tenant, session, body)
        await sms.send_sms(settings.twilio_account_sid, settings.twilio_auth_token, to, from_, reply.text)

    # ------------------------------------------------------------- voice
    async def twilio_params(request: Request) -> dict[str, str]:
        params = dict(parse_qsl((await request.body()).decode()))
        if settings.twilio_auth_token:
            base = settings.public_base_url.rstrip("/")
            url = (base + request.url.path + (("?" + request.url.query) if request.url.query else "")) if base \
                else str(request.url)
            if not voice.valid_twilio_signature(settings.twilio_auth_token, url, params,
                                                request.headers.get("x-twilio-signature", "")):
                raise HTTPException(403, "bad signature")
        return params

    def xml(body: str) -> Response:
        return Response(body, media_type="application/xml")

    def voice_tenant(params: dict) -> Tenant | None:
        return repo.by_voice_number(normalize_phone(params.get("To", "")))

    def call_key(tenant: Tenant, params: dict) -> str:
        return f"call:{tenant.id}:{params.get('CallSid', 'test')}"

    @app.post("/voice/incoming")
    async def voice_incoming(request: Request):
        params = await twilio_params(request)
        tenant = voice_tenant(params)
        if not tenant or not tenant.active or not tenant.voice_allowed:
            return xml(voice.unavailable_twiml())
        return xml(voice.menu_twiml(runtime.get(tenant)[0]))

    @app.post("/voice/lang")
    async def voice_lang(request: Request):
        params = await twilio_params(request)
        tenant = voice_tenant(params)
        if not tenant:
            return xml(voice.unavailable_twiml())
        business = runtime.get(tenant)[0]
        lang = request.query_params.get("lang") or voice.lang_from_digit(business, params.get("Digits"))
        greeting = voice.greeting_for(business, lang)
        session = sessions.get(call_key(tenant, params), "voice", caller_phone=params.get("From"), language=lang)
        session.greeting = greeting
        return xml(voice.gather_twiml(greeting, lang))

    @app.post("/voice/turn")
    async def voice_turn(request: Request):
        params = await twilio_params(request)
        tenant = voice_tenant(params)
        lang = request.query_params.get("lang", "en")
        if not tenant:
            return xml(voice.unavailable_twiml(lang))
        key = call_key(tenant, params)
        speech = (params.get("SpeechResult") or "").strip()
        if not speech:
            retries = int(request.query_params.get("retries", "0"))
            if retries >= 1:
                sessions.drop(key)
                return xml(voice.hangup_twiml(voice.bye_text(lang), lang))
            return xml(voice.gather_twiml(voice.no_input_text(lang), lang, retries=retries + 1))
        session = sessions.get(key, "voice", caller_phone=params.get("From"), language=lang)
        # бот работает в фоне, а Twilio тем временем слышит «один момент» и опрашивает /voice/poll
        voice_jobs[key] = asyncio.create_task(handle_message(tenant, session, speech))
        return xml(voice.wait_twiml(lang, first=True))

    @app.post("/voice/poll")
    async def voice_poll(request: Request):
        params = await twilio_params(request)
        tenant = voice_tenant(params)
        lang = request.query_params.get("lang", "en")
        if not tenant:
            return xml(voice.unavailable_twiml(lang))
        key = call_key(tenant, params)
        job = voice_jobs.get(key)
        if job is None:
            return xml(voice.gather_twiml(voice.no_input_text(lang), lang))
        if not job.done():
            return xml(voice.wait_twiml(lang, first=False))
        voice_jobs.pop(key, None)
        reply: Reply = job.result()
        if reply.ended:
            sessions.drop(key)
            return xml(voice.hangup_twiml(reply.text, lang))
        return xml(voice.gather_twiml(reply.text, lang))

    @app.post("/voice/status")
    async def voice_status(request: Request):
        params = await twilio_params(request)
        tenant = voice_tenant(params)
        if tenant and params.get("CallStatus") in ("completed", "failed", "busy", "no-answer", "canceled"):
            sessions.drop(call_key(tenant, params))
            if params.get("CallStatus") == "completed":  # минуты звонков по тарифу
                try:
                    repo.add_voice_seconds(tenant.id, int(params.get("CallDuration") or 0))
                except ValueError:
                    pass
        return PlainTextResponse("ok")

    return app


def build_default_app() -> FastAPI:
    try:
        from dotenv import load_dotenv
        load_dotenv(Path(__file__).resolve().parent.parent / ".env")
    except ImportError:
        pass
    logging.basicConfig(level=logging.INFO)
    return create_app()
