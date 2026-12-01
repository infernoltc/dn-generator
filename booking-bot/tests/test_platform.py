"""Тесты платформы: регистрация, кабинет, изоляция бизнесов, каналы, оплата. Без сети и без ключа."""
import hashlib
import hmac
import json
import re
import time
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.db import Database
from app.mailer import Mailer
from app.server import create_app
from app.store import Store
from app.tenants import TenantRepo, now_utc
from conftest import FakeClient, text, tool


@pytest.fixture
def env(tmp_path, monkeypatch):
    settings = Settings(secret_key="test-secret", public_base_url="https://bot.example", insecure_cookies="1",
                        stripe_webhook_secret="whsec_test", twilio_auth_token="", whatsapp_app_secret="",
                        operator_emails="boss@citabot.example")
    db = Database(":memory:")
    client = FakeClient(default="Hola, ¿en qué puedo ayudarle?")
    mailer = Mailer(host="")
    app = create_app(settings=settings, db=db, client=client, mailer=mailer)
    http = TestClient(app, follow_redirects=False)
    return {"app": app, "http": http, "db": db, "client": client, "repo": app.state.repo, "mailer": mailer}


def signup(http, email="ana@example.com", name="Nails by Ana", niche="nails", country="ES", langs="es, en, ru"):
    r = http.post("/signup", data={"email": email, "password": "supersecret", "business_name": name,
                                    "owner_name": "Ana", "niche": niche, "country": country, "client_langs": langs})
    assert r.status_code == 303, r.text[:500]
    return r


def csrf_from(http, path="/app/settings"):
    page = http.get(path).text
    m = re.search(r'name="csrf" value="([0-9a-f]+)"', page) or re.search(r'const CSRF = "([0-9a-f]+)"', page)
    assert m, "csrf not found"
    return m.group(1)


def test_landing_in_four_languages(env):
    http = env["http"]
    assert "Your receptionist" not in http.get("/?lang=en").text  # не дублируем заголовок
    for lang, phrase in [("ru", "Ваш администратор"), ("en", "never sleeps"), ("es", "no duerme"), ("ca", "no dorm")]:
        r = http.get(f"/?lang={lang}")
        assert r.status_code == 200 and phrase in r.text and f'lang="{lang}"' in r.text
    assert "/b/demo" in http.get("/").text


def test_demo_tenant_exists(env):
    r = env["http"].get("/b/demo")
    assert r.status_code == 200 and "Sonrisa" in r.text


def test_signup_creates_business_from_template(env):
    http, repo = env["http"], env["repo"]
    r = signup(http)
    assert r.headers["location"] == "/app/settings?welcome=1"
    page = http.get("/app/settings?welcome=1")
    assert page.status_code == 200
    user = repo.db.one("SELECT tenant_id FROM users WHERE email='ana@example.com'")
    tenant = repo.get(user["tenant_id"])
    assert tenant.slug == "nails-by-ana" and tenant.plan == "trial" and tenant.trial_active
    cfg = tenant.config
    assert cfg["timezone"] == "Europe/Madrid" and cfg["languages"][:3] == ["es", "en", "ru"]
    assert any(s["id"] == "manicure" for s in cfg["services"]) and cfg["staff"][0]["name"] == "Ana"
    # дубликат email
    r = http.post("/signup", data={"email": "ana@example.com", "password": "supersecret", "business_name": "X",
                                    "niche": "nails", "country": "ES"})
    assert r.status_code == 400


def test_login_logout_and_auth_required(env):
    http = env["http"]
    signup(http)
    http.cookies.clear()
    assert http.get("/app").status_code == 303
    assert http.post("/login", data={"email": "ana@example.com", "password": "wrong-pass"}).status_code == 400
    assert http.post("/login", data={"email": "ANA@example.com", "password": "supersecret"}).status_code == 303
    assert http.get("/app").status_code == 200


def test_csrf_required(env):
    http = env["http"]
    signup(http)
    r = http.post("/api/app/config", json={"config": {}})
    assert r.status_code == 403


def test_save_settings_and_validation(env):
    http, repo = env["http"], env["repo"]
    signup(http)
    token = csrf_from(http)
    tenant = repo.by_slug("nails-by-ana")
    cfg = dict(tenant.config)
    cfg["services"] = cfg["services"] + [{"id": "svc_x", "name": {"es": "Uñas francesas"}, "duration_min": 75, "price": "35 €"}]
    cfg["hours"]["sun"] = [["10:00", "14:00"]]
    r = http.post("/api/app/config", json={"config": cfg, "slug": "ana-nails"}, headers={"X-CSRF-Token": token})
    assert r.json() == {"ok": True, "slug": "ana-nails"}
    t2 = repo.by_slug("ana-nails")
    assert any(s["name"].get("es") == "Uñas francesas" for s in t2.config["services"])
    # ошибка валидации показывается владельцу
    bad = dict(t2.config, services=[])
    r = http.post("/api/app/config", json={"config": bad}, headers={"X-CSRF-Token": token})
    assert r.status_code == 400 and "услуг" in r.json()["error"].lower()
    # занятый адрес
    r = http.post("/api/app/config", json={"config": t2.config, "slug": "demo"}, headers={"X-CSRF-Token": token})
    assert r.status_code == 400


def test_public_chat_uses_business_prompt(env):
    http, client = env["http"], env["client"]
    signup(http)
    r = http.post("/api/b/nails-by-ana/chat", json={"session_id": "s1", "message": "Hola"})
    assert r.status_code == 200 and r.json()["reply"].startswith("Hola")
    system = client.calls[-1]["system"]
    assert "Nails by Ana" in system and "nail salon" in system and "manicure" in system
    assert http.get("/b/nails-by-ana").status_code == 200
    assert http.get("/b/nope").status_code == 404


def test_expired_trial_blocks_bot_without_calling_model(env):
    http, repo, client = env["http"], env["repo"], env["client"]
    signup(http)
    tenant = repo.by_slug("nails-by-ana")
    repo.set(tenant.id, trial_ends_at=(now_utc() - timedelta(days=1)).isoformat())
    n = len(client.calls)
    r = http.post("/api/b/nails-by-ana/chat", json={"session_id": "s1", "message": "Hola", "language": "es"})
    assert r.json()["ended"] and len(client.calls) == n
    assert "trial has ended" in http.get("/app").text
    assert "закончился" in http.get("/app?lang=ru").text


def test_tenants_are_isolated(env):
    db = env["db"]
    repo = TenantRepo(db)
    from app.niches import build_config
    a = repo.create(build_config("barber", "ES", "Barber A"), "barber")
    b = repo.create(build_config("barber", "ES", "Barber B"), "barber")
    sa, sb = Store(a.business(), db), Store(b.business(), db)
    slot = sa.find_free_slots("haircut")[0]
    booking = sa.create_booking("haircut", slot.start.isoformat(), slot.staff_id, "Juan", "600112233")
    # тот же staff_id "owner" у второго бизнеса свободен в это время
    assert slot.start in {s.start for s in sb.find_free_slots("haircut", limit=50)}
    assert sb.find_bookings("600112233") == [] and sb.list_bookings() == []
    with pytest.raises(Exception):
        sb.get_booking(booking["id"])


def test_unverified_channel_needs_booking_code(env):
    db = env["db"]
    repo = TenantRepo(db)
    from app.agent import BookingAgent, SessionManager
    from app.niches import build_config
    t = repo.create(build_config("barber", "ES", "Barber C"), "barber")
    store = Store(t.business(), db)
    slot = store.find_free_slots("haircut")[0]
    store.create_booking("haircut", slot.start.isoformat(), slot.staff_id, "Víctima", "611111111")
    client = FakeClient([[tool("t1", "find_my_bookings", {"patient_phone": "611111111", "booking_code": None})],
                         lambda kw: [text(kw["messages"][-1]["content"][0]["content"])]])
    agent = BookingAgent(t.business(), store, Settings(), client=client)
    r = agent.reply(SessionManager().get("web:x", "web"), "¿Qué citas tengo? Mi teléfono 611111111")
    assert "booking code" in r.text and "Víctima" not in r.text


def test_dashboard_lists_bookings_and_owner_cancel(env):
    http, repo, db = env["http"], env["repo"], env["db"]
    signup(http)
    tenant = repo.by_slug("nails-by-ana")
    store = Store(tenant.business(), db)
    slot = store.find_free_slots("manicure")[0]
    b = store.create_booking("manicure", slot.start.isoformat(), slot.staff_id, "Lucía Pérez", "600112233", channel="web")
    page = http.get("/app").text
    assert "Lucía Pérez" in page and b["id"] in page
    token = csrf_from(http, "/app")
    assert http.post(f"/app/bookings/{b['id']}/cancel", data={"csrf": token}).status_code == 303
    assert store.get_booking(b["id"])["status"] == "cancelled"


def test_telegram_connect_and_webhook(env, monkeypatch):
    http, repo = env["http"], env["repo"]
    sent = []

    async def fake_connect(token, url, secret):
        assert url == "https://bot.example/webhooks/telegram/" + tenant.id
        return "ana_nails_bot"

    async def fake_send(token, chat_id, body):
        sent.append((chat_id, body))

    async def noop(*a, **k):
        return None

    monkeypatch.setattr("app.channels.telegram.connect", fake_connect)
    monkeypatch.setattr("app.channels.telegram.send_message", fake_send)
    monkeypatch.setattr("app.channels.telegram.send_typing", noop)
    signup(http)
    tenant = repo.by_slug("nails-by-ana")
    token = csrf_from(http, "/app/channels")
    # без подтверждённого email подключить Telegram нельзя
    r = http.post("/app/channels/telegram", data={"csrf": token, "token": "123456789:" + "A" * 35})
    assert r.headers["location"] == "/app/channels?error=verify"
    repo.mark_verified(repo.user_by_email("ana@example.com")["id"])
    r = http.post("/app/channels/telegram", data={"csrf": token, "token": "123456789:" + "A" * 35})
    assert r.status_code == 303
    tenant = repo.get(tenant.id)
    assert tenant.telegram_username == "ana_nails_bot"
    assert f"start=owner_{tenant.owner_link_code}" in http.get("/app/channels").text

    url = f"/webhooks/telegram/{tenant.id}"
    upd = lambda chat, txt: {"message": {"chat": {"id": chat, "type": "private"}, "from": {"id": chat}, "text": txt}}
    assert http.post(url, json=upd(1, "hi"), headers={"X-Telegram-Bot-Api-Secret-Token": "wrong"}).status_code == 403
    hdr = {"X-Telegram-Bot-Api-Secret-Token": tenant.telegram_secret}
    # владелец привязывает уведомления
    http.post(url, json=upd(777, f"/start owner_{tenant.owner_link_code}"), headers=hdr)
    assert repo.get(tenant.id).owner_tg_chat_id == "777" and sent[-1][0] == 777
    # клиент пишет боту
    http.post(url, json=upd(555, "Hola, quiero una manicura"), headers=hdr)
    assert sent[-1] == (555, "Hola, ¿en qué puedo ayudarle?")


def test_owner_notified_about_booking(env, monkeypatch):
    http, repo, db = env["http"], env["repo"], env["db"]
    sent = []

    async def fake_send(token, chat_id, body):
        sent.append((chat_id, body))

    monkeypatch.setattr("app.channels.telegram.send_message", fake_send)
    signup(http)
    tenant = repo.by_slug("nails-by-ana")
    repo.set(tenant.id, telegram_token="1:x", owner_tg_chat_id="777")
    slot = Store(tenant.business(), db).find_free_slots("manicure")[0]
    env["client"].script = [
        [tool("t1", "create_booking", {"service_id": "manicure", "start": slot.start.isoformat(), "staff_id": slot.staff_id,
                                       "patient_name": "Marta", "patient_phone": "+34600112233", "insurance": None,
                                       "language": "es", "notes": None})],
        [text("¡Listo!")],
    ]
    r = http.post("/api/b/nails-by-ana/chat", json={"session_id": "s9", "message": "Reserva"})
    assert r.json()["events"][0]["type"] == "booking_created"
    assert sent and sent[-1][0] == "777" and "Marta" in sent[-1][1]


def test_whatsapp_routes_by_phone_number_id(env, monkeypatch):
    http, repo = env["http"], env["repo"]
    sent = []

    async def fake_send(token, pid, to, body):
        sent.append((pid, to, body))

    monkeypatch.setattr("app.channels.whatsapp.send_text", fake_send)
    signup(http)
    tenant = repo.by_slug("nails-by-ana")
    repo.set(tenant.id, wa_phone_number_id="PNID1")
    payload = {"entry": [{"changes": [{"value": {"metadata": {"phone_number_id": "PNID1"},
                                                 "contacts": [{"wa_id": "34600112233", "profile": {"name": "Laura"}}],
                                                 "messages": [{"from": "34600112233", "id": "w1", "type": "text",
                                                               "text": {"body": "Hola"}}]}}]}]}
    assert http.post("/webhooks/whatsapp", json=payload).status_code == 200
    assert sent == [("PNID1", "34600112233", "Hola, ¿en qué puedo ayudarle?")]
    sent.clear()
    payload["entry"][0]["changes"][0]["value"]["metadata"]["phone_number_id"] = "UNKNOWN"
    http.post("/webhooks/whatsapp", json=payload)
    assert sent == []


def test_voice_routes_by_dialed_number(env):
    http, repo = env["http"], env["repo"]
    signup(http)
    tenant = repo.by_slug("nails-by-ana")
    repo.set(tenant.id, voice_number="+34911222333")
    form = {"CallSid": "CA1", "From": "+34600112233", "To": "+34 911 222 333"}
    menu = http.post("/voice/incoming", data=form).text
    assert "Para español, pulse 1." in menu and "For English, press 2." in menu and "нажмите 3" in menu
    r = http.post("/voice/lang", data={**form, "Digits": "2"})
    assert 'language="en-GB"' in r.text and "Nails by Ana" in r.text
    assert "/voice/poll" in http.post("/voice/turn?lang=en", data={**form, "SpeechResult": "I want a manicure"}).text
    for _ in range(50):
        r = http.post("/voice/poll?lang=en", data=form)
        if "<Gather" in r.text:
            break
        time.sleep(0.02)
    assert "Hola, ¿en qué puedo ayudarle?" in r.text
    # неизвестный номер
    assert "<Hangup/>" in http.post("/voice/incoming", data={**form, "To": "+34999"}).text


def test_stripe_webhook_activates_plan(env):
    http, repo = env["http"], env["repo"]
    signup(http)
    tenant = repo.by_slug("nails-by-ana")
    event = {"type": "checkout.session.completed", "data": {"object": {
        "client_reference_id": tenant.id, "customer": "cus_1", "subscription": "sub_1", "metadata": {"plan": "pro"}}}}
    payload = json.dumps(event).encode()
    ts = str(int(time.time()))
    sig = hmac.new(b"whsec_test", f"{ts}.".encode() + payload, hashlib.sha256).hexdigest()
    assert http.post("/webhooks/stripe", content=payload, headers={"Stripe-Signature": f"t={ts},v1=bad"}).status_code == 400
    assert http.post("/webhooks/stripe", content=payload, headers={"Stripe-Signature": f"t={ts},v1={sig}"}).status_code == 200
    t2 = repo.get(tenant.id)
    assert t2.plan == "pro" and t2.stripe_customer_id == "cus_1" and t2.active
    # отмена подписки
    event = {"type": "customer.subscription.deleted", "data": {"object": {"status": "canceled", "metadata": {"tenant_id": tenant.id}}}}
    payload = json.dumps(event).encode()
    sig = hmac.new(b"whsec_test", f"{ts}.".encode() + payload, hashlib.sha256).hexdigest()
    http.post("/webhooks/stripe", content=payload, headers={"Stripe-Signature": f"t={ts},v1={sig}"})
    assert repo.get(tenant.id).plan == "expired"


def test_widget_and_pages_render(env):
    http = env["http"]
    signup(http)
    js = http.get("/widget.js?b=nails-by-ana").text
    assert "https://bot.example/b/nails-by-ana?embed=1" in js
    for path in ["/app", "/app/settings", "/app/channels", "/app/billing", "/signup", "/login"]:
        assert http.get(path).status_code == 200, path
    for lang in ["ru", "en", "es"]:
        assert http.get(f"/app?lang={lang}").status_code == 200


def test_channels_page_explains_call_forwarding(env):
    http, repo = env["http"], env["repo"]
    signup(http)
    tenant = repo.by_slug("nails-by-ana")
    page = http.get("/app/channels").text
    assert 'id="call-forwarding"' in page
    assert "**67*" in page and "##002#" in page
    repo.set(tenant.id, voice_number="+34911222333")
    page = http.get("/app/channels").text
    assert "**67*+34911222333#" in page
    assert "**61*+34911222333**20#" in page
