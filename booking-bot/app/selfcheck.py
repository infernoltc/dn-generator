"""Проверка настроек на сервере: python -m app.selfcheck [--send-test-email you@example.com]

Делает настоящие запросы: один короткий запрос к Claude (стоит доли цента), вход на SMTP,
проверку цен в Stripe и доступности сайта по PUBLIC_BASE_URL. Ничего не меняет.
"""
from __future__ import annotations

import argparse
import asyncio
import smtplib
import ssl
import sys

import httpx

from .config import load_settings
from .mailer import Mailer

OK, WARN, FAIL = "✅", "⚠️ ", "❌"
results: list[tuple[str, str, str]] = []


def report(status: str, name: str, detail: str = "") -> None:
    results.append((status, name, detail))
    print(f"{status} {name}" + (f" — {detail}" if detail else ""), flush=True)


def check_claude(settings) -> None:
    try:
        from .platform import LazyClaude
        client = LazyClaude(settings)  # ключ из .env или из «Настроек платформы»
        r = client.messages.create(
            model=settings.model, max_tokens=1024, output_config={"effort": "low"},
            messages=[{"role": "user", "content": "Reply with exactly: OK"}],
        )
        text = "".join(b.text for b in r.content if b.type == "text").strip()
        report(OK, "Claude API", f"модель {r.model}, ответ: {text[:20]!r}")
    except Exception as e:
        report(FAIL, "Claude API", f"{type(e).__name__}: {e}"[:300])


def check_smtp(mailer: Mailer, send_to: str | None) -> None:
    if not mailer.configured:
        report(WARN, "Почта (SMTP)", "SMTP_HOST не задан — письма будут только в логе сервера")
        return
    try:
        if mailer.security == "ssl":
            s = smtplib.SMTP_SSL(mailer.host, mailer.port, context=ssl.create_default_context(), timeout=15)
        else:
            s = smtplib.SMTP(mailer.host, mailer.port, timeout=15)
            if mailer.security == "starttls":
                s.starttls(context=ssl.create_default_context())
        if mailer.user:
            s.login(mailer.user, mailer.password)
        s.quit()
        report(OK, "Почта (SMTP)", f"вход на {mailer.host}:{mailer.port} успешен")
    except Exception as e:
        report(FAIL, "Почта (SMTP)", f"{type(e).__name__}: {e}"[:300])
        return
    if send_to:
        sent = asyncio.run(mailer.send(send_to, "CitaBot: тестовое письмо",
                                       "Если вы это читаете — отправка писем работает."))
        report(OK if sent else FAIL, "Тестовое письмо", send_to)


def check_stripe(settings) -> None:
    if not settings.stripe_secret_key:
        report(WARN, "Stripe", "не настроен — оплата в кабинете будет «напишите нам»")
        return
    mode = "тестовый режим" if settings.stripe_secret_key.startswith(("sk_test", "rk_test")) else "боевой режим"
    for name, price in (("basic", settings.stripe_price_basic), ("pro", settings.stripe_price_pro),
                        ("voice", settings.stripe_price_voice)):
        if not price:
            report(WARN, f"Stripe цена {name}", "STRIPE_PRICE_* не задан")
            continue
        try:
            r = httpx.get(f"https://api.stripe.com/v1/prices/{price}", auth=(settings.stripe_secret_key, ""), timeout=15)
            data = r.json()
            if r.status_code == 200:
                amount = (data.get("unit_amount") or 0) / 100
                rec = (data.get("recurring") or {}).get("interval", "одноразовая!")
                status = OK if data.get("recurring") else FAIL
                report(status, f"Stripe цена {name}", f"{amount} {data.get('currency', '').upper()} / {rec} ({mode})")
            else:
                report(FAIL, f"Stripe цена {name}", data.get("error", {}).get("message", str(r.status_code)))
        except Exception as e:
            report(FAIL, f"Stripe цена {name}", str(e)[:200])
    if not settings.stripe_webhook_secret:
        report(WARN, "Stripe вебхук", "STRIPE_WEBHOOK_SECRET не задан — тариф не включится после оплаты")


def check_public(settings) -> None:
    base = settings.public_base_url.rstrip("/")
    if not base:
        report(FAIL, "PUBLIC_BASE_URL", "не задан — не будут работать Telegram, виджет, ссылки в письмах")
        return
    if not base.startswith("https://"):
        report(WARN, "PUBLIC_BASE_URL", "не https — Telegram и cookie входа требуют https")
    try:
        r = httpx.get(base + "/health", timeout=15, follow_redirects=True)
        report(OK if r.status_code == 200 else FAIL, "Сайт снаружи", f"{base}/health → HTTP {r.status_code}")
    except Exception as e:
        report(WARN, "Сайт снаружи", f"{base} недоступен изнутри контейнера ({type(e).__name__}); проверьте в браузере")


def check_misc(settings) -> None:
    if settings.skip_email_verification:
        report(WARN, "SKIP_EMAIL_VERIFICATION", "тестовый режим: email не проверяется — выключите перед боевым запуском")
    if settings.insecure_cookies:
        report(FAIL, "INSECURE_COOKIES", "включено — на сервере с https его нужно выключить")
    report(OK if settings.operator_emails else WARN, "OPERATOR_EMAILS",
           settings.operator_emails or "не задан — панель /ops никому не доступна")
    report(OK if settings.secret_key else WARN, "SECRET_KEY",
           "задан" if settings.secret_key else "не задан — будет использован data/.secret_key (тоже нормально)")
    for name, value in (("TWILIO_AUTH_TOKEN (телефон)", settings.twilio_auth_token),
                        ("WHATSAPP_TOKEN", settings.whatsapp_token),
                        ("WHATSAPP_APP_SECRET", settings.whatsapp_app_secret)):
        report(OK if value else WARN, name, "задан" if value else "не задан — канал выключен")


def main() -> int:
    parser = argparse.ArgumentParser(description="Проверка настроек CitaBot")
    parser.add_argument("--send-test-email", metavar="EMAIL")
    parser.add_argument("--skip-claude", action="store_true")
    args = parser.parse_args()
    settings = load_settings()
    try:  # значения, заданные оператором на сайте (/ops/platform), поверх .env
        from .db import Database
        from .platform import PlatformConfig
        PlatformConfig(Database(settings.db_path), settings)
    except Exception as e:  # noqa: BLE001
        print(f"(настройки из базы не прочитаны: {e})")
    print("Проверка CitaBot\n")
    check_misc(settings)
    check_public(settings)
    if not args.skip_claude:
        check_claude(settings)
    check_smtp(Mailer(), args.send_test_email)
    check_stripe(settings)
    fails = sum(1 for s, _, _ in results if s == FAIL)
    print(f"\nИтого: {fails} ошибок, {sum(1 for s, _, _ in results if s == WARN)} предупреждений")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
