"""Первая настройка по одноразовой ссылке и настройки платформы на сайте."""
from fastapi.testclient import TestClient

from app.config import Settings
from app.db import Database
from app.mailer import Mailer
from app.server import create_app
from conftest import FakeClient


def make(token="tok123", **kw):
    settings = Settings(secret_key="t", public_base_url="https://bot.example", insecure_cookies="1",
                        setup_token=token, operator_emails="", anthropic_api_key="", **kw)
    db = Database(":memory:")
    app = create_app(settings=settings, db=db, client=FakeClient(), mailer=Mailer(host=""))
    return app, TestClient(app, follow_redirects=False), settings


def csrf(page: str) -> str:
    import re
    return re.search(r'name="csrf" value="([^"]+)"', page).group(1)


def test_setup_requires_token():
    _, http, _ = make()
    assert http.get("/setup").status_code == 404
    assert http.get("/setup?token=wrong").status_code == 404
    assert http.post("/setup", data={"token": "wrong", "email": "a@b.co", "password": "12345678"}).status_code == 404
    _, http2, _ = make(token="")
    assert http2.get("/setup?token=").status_code == 404  # без SETUP_TOKEN страницы нет


def test_setup_creates_operator_once_and_stores_key():
    app, http, settings = make()
    assert http.get("/setup?token=tok123").status_code == 200
    r = http.post("/setup", data={"token": "tok123", "email": "Boss@Example.com", "password": "secret-pass",
                                  "anthropic_api_key": "sk-ant-test-1234"})
    assert r.status_code == 303 and r.headers["location"].startswith("/ops/platform")
    assert settings.anthropic_api_key == "sk-ant-test-1234"
    assert "boss@example.com" in settings.operator_emails
    page = http.get("/ops/platform").text
    assert "1234" in page and "sk-ant-test-1234" not in page  # ключ показан только маской
    assert http.get("/ops").status_code == 200
    # ссылка одноразовая
    assert http.get("/setup?token=tok123").status_code == 404
    # настройки сохраняются в базе и переживают перезапуск
    db = app.state.db
    s2 = Settings(secret_key="t", operator_emails="", anthropic_api_key="")
    create_app(settings=s2, db=db, client=FakeClient(), mailer=Mailer(host=""))
    assert s2.anthropic_api_key == "sk-ant-test-1234" and "boss@example.com" in s2.operator_emails


def test_platform_page_saves_settings_and_keeps_blank_secrets():
    _, http, settings = make()
    http.post("/setup", data={"token": "tok123", "email": "boss@example.com", "password": "secret-pass",
                              "anthropic_api_key": "sk-ant-old-9999"})
    token = csrf(http.get("/ops/platform").text)
    r = http.post("/ops/platform", data={"csrf": token, "anthropic_api_key": "", "twilio_account_sid": "AC1",
                                         "twilio_auth_token": "tw-secret", "operator_emails": "other@example.com",
                                         "company_name": "Cita Labs LLC"})
    assert r.status_code == 200
    assert settings.anthropic_api_key == "sk-ant-old-9999"  # пустое поле секрета — без изменений
    assert settings.twilio_account_sid == "AC1" and settings.twilio_auth_token == "tw-secret"
    assert "boss@example.com" in settings.operator_emails and "other@example.com" in settings.operator_emails
    assert "Cita Labs LLC" in http.get("/legal?lang=es").text


def test_platform_page_hidden_from_regular_users():
    from test_platform import signup
    _, http, _ = make()
    signup(http, email="x@example.com", name="Biz X", niche="other")
    assert http.get("/ops/platform").status_code == 404
    assert http.post("/ops/platform", data={"anthropic_api_key": "sk-evil"}).status_code in (403, 404)
