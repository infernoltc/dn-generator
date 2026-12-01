"""Оплата подписки через Stripe Checkout и Customer Portal (без SDK — простые HTTP-запросы)."""
from __future__ import annotations

import hashlib
import hmac
import json
import time

import httpx

STRIPE_API = "https://api.stripe.com/v1"
PLANS = {  # цены показываются в кабинете; реальные цены задаются в Stripe (STRIPE_PRICE_*)
    "basic": {"price_eur": 29},
    "pro": {"price_eur": 79},
    "voice": {"price_eur": 199},
}
# США и Канада: своя сетка в долларах, телефон уже в среднем тарифе
PLANS_USD = {"basic": 49, "pro": 129, "voice": 249}


def plan_prices(currency: str) -> dict[str, int]:
    return dict(PLANS_USD) if currency == "USD" else {k: v["price_eur"] for k, v in PLANS.items()}


class BillingError(Exception):
    pass


async def _post(secret_key: str, path: str, data: dict) -> dict:
    async with httpx.AsyncClient(timeout=20) as http:
        r = await http.post(f"{STRIPE_API}/{path}", data=data, auth=(secret_key, ""))
    body = r.json()
    if r.status_code >= 300:
        raise BillingError(body.get("error", {}).get("message", f"HTTP {r.status_code}"))
    return body


async def create_checkout(secret_key: str, price_id: str, plan: str, tenant_id: str, email: str,
                          success_url: str, cancel_url: str, customer_id: str | None = None) -> str:
    data = {
        "mode": "subscription",
        "line_items[0][price]": price_id,
        "line_items[0][quantity]": "1",
        "success_url": success_url,
        "cancel_url": cancel_url,
        "client_reference_id": tenant_id,
        "metadata[tenant_id]": tenant_id,
        "metadata[plan]": plan,
        "subscription_data[metadata][tenant_id]": tenant_id,
        "subscription_data[metadata][plan]": plan,
        "allow_promotion_codes": "true",  # промокоды (например, для рекламы у блогеров)
        # адрес плательщика обязателен: по стране карты/адреса видно, если из США платят по евровому тарифу
        "billing_address_collection": "required",
    }
    if customer_id:
        data["customer"] = customer_id
    else:
        data["customer_email"] = email
    session = await _post(secret_key, "checkout/sessions", data)
    return session["url"]


async def create_portal(secret_key: str, customer_id: str, return_url: str) -> str:
    session = await _post(secret_key, "billing_portal/sessions", {"customer": customer_id, "return_url": return_url})
    return session["url"]


def verify_webhook(payload: bytes, sig_header: str | None, secret: str, tolerance: int = 300) -> dict:
    """Проверка подписи Stripe-Signature (t=...,v1=...). Возвращает событие."""
    if not sig_header:
        raise BillingError("no signature")
    parts = dict(p.split("=", 1) for p in sig_header.split(",") if "=" in p)
    ts = parts.get("t")
    sigs = [v for k, v in (p.split("=", 1) for p in sig_header.split(",") if "=" in p) if k == "v1"]
    if not ts or not sigs:
        raise BillingError("bad signature header")
    expected = hmac.new(secret.encode(), f"{ts}.".encode() + payload, hashlib.sha256).hexdigest()
    if not any(hmac.compare_digest(expected, s) for s in sigs):
        raise BillingError("signature mismatch")
    if abs(time.time() - int(ts)) > tolerance:
        raise BillingError("timestamp too old")
    return json.loads(payload)
