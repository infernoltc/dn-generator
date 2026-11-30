"""США: SMS-канал, оплата в долларах, телефон в среднем тарифе, уведомления владельцу на email."""
import base64
import hashlib
import hmac
import re
import time

from app.store import Store
from conftest import text, tool
from test_platform import csrf_from, env, signup  # noqa: F401


def us_business(env, verified=True):
    http, repo = env["http"], env["repo"]
    signup(http, email="owner@bright.example", name="Bright Smile", niche="dental", country="US", langs="en, es")
    tenant = repo.by_slug("bright-smile")
    repo.set(tenant.id, voice_number="+15125550100")
    if verified:
        repo.mark_verified(repo.user_by_email("owner@bright.example")["id"])
    return repo.get(tenant.id)


def test_us_business_gets_dollar_plans_and_phone_in_middle_plan(env):
    tenant = us_business(env)
    assert tenant.currency == "USD" and tenant.config["emergency_number"] == "911"
    page = env["http"].get("/app/billing?lang=en").text
    assert "$49" in page and "$129" in page and "$249" in page and "Phone + Chat" in page and "€" not in page
    env["repo"].set(tenant.id, plan="pro")
    assert env["repo"].get(tenant.id).voice_allowed
    # а в евро «Бизнес» без телефона
    signup(env["http"], email="eu@x.example", name="Salon EU", niche="hair", country="ES")
    eu = env["repo"].by_slug("salon-eu")
    env["repo"].set(eu.id, plan="pro")
    assert not env["repo"].get(eu.id).voice_allowed and env["repo"].get(eu.id).currency == "EUR"


def test_checkout_uses_usd_price(env, monkeypatch):
    seen = {}

    async def fake_checkout(key, price, plan, tid, email, ok, cancel, customer=None):
        seen["price"] = price
        return "https://checkout.stripe.example/s"

    monkeypatch.setattr("app.billing.create_checkout", fake_checkout)
    settings = env["app"].state.runtime.settings  # включаем Stripe в настройках этого приложения
    settings.stripe_secret_key = "sk_test_x"
    settings.stripe_price_pro_usd = "price_usd_pro"
    settings.stripe_price_pro = "price_eur_pro"
    us_business(env)
    token = csrf_from(env["http"], "/app/billing")
    r = env["http"].post("/app/billing/checkout", data={"csrf": token, "plan": "pro"})
    assert r.status_code == 303 and seen["price"] == "price_usd_pro"


def test_sms_routes_to_business_and_replies(env, monkeypatch):
    sent = []

    async def fake_send(sid, token, from_, to, body):
        sent.append((from_, to, body))
        return True

    monkeypatch.setattr("app.channels.sms.send_sms", fake_send)
    us_business(env)
    form = {"From": "+15125559999", "To": "+15125550100", "Body": "Hi, can I book a cleaning?"}
    r = env["http"].post("/webhooks/sms", data=form)
    assert r.status_code == 200 and "<Response/>" in r.text
    assert sent == [("+15125550100", "+15125559999", "Hola, ¿en qué puedo ayudarle?")]
    # системный промпт получил правила SMS-канала и подтверждённый номер
    first = env["client"].calls[-1]["messages"][0]["content"][0]["text"]
    assert "SMS TEXT MESSAGE" in first and "+15125559999" in first
    # STOP и неизвестный номер — без ответа
    sent.clear()
    env["http"].post("/webhooks/sms", data={**form, "Body": "STOP"})
    env["http"].post("/webhooks/sms", data={**form, "To": "+19999999999"})
    assert sent == []


def test_sms_requires_twilio_signature_when_configured(env):
    us_business(env)
    settings = env["app"].state.runtime.settings
    settings.twilio_auth_token = "tw_secret"
    form = {"From": "+15125559999", "To": "+15125550100", "Body": "Hi"}
    assert env["http"].post("/webhooks/sms", data=form).status_code == 403
    url = "https://bot.example/webhooks/sms"
    payload = url + "".join(k + form[k] for k in sorted(form))
    sig = base64.b64encode(hmac.new(b"tw_secret", payload.encode(), hashlib.sha1).digest()).decode()
    assert env["http"].post("/webhooks/sms", data=form, headers={"X-Twilio-Signature": sig}).status_code == 200


def test_owner_gets_email_about_new_booking_and_can_turn_it_off(env):
    tenant = us_business(env)
    store = Store(tenant.business(), env["db"])
    slot = store.find_free_slots("cleaning")[0]
    env["client"].script = [
        [tool("t1", "create_booking", {"service_id": "cleaning", "start": slot.start.isoformat(), "staff_id": slot.staff_id,
                                       "patient_name": "Emily R", "patient_phone": "+15125551234", "insurance": "PPO",
                                       "language": "en", "notes": None})],
        [text("You're booked!")],
    ]
    n = len(env["mailer"].outbox)
    env["http"].post("/api/b/bright-smile/chat", json={"session_id": "s1", "message": "book me"})
    mails = env["mailer"].outbox[n:]
    assert len(mails) == 1 and mails[0]["to"] == "owner@bright.example" and "Emily R" in mails[0]["text"]
    # выключаем
    token = csrf_from(env["http"], "/app/channels")
    env["http"].post("/app/channels/email-notify", data={"csrf": token, "on": "0"})
    assert env["repo"].get(tenant.id).notify_email == 0
