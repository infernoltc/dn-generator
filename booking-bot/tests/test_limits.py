"""Лимиты тарифов: счётчик разговоров, перерасход, защита от спама, предупреждения владельцу."""
import pytest

from app import limits
from app.i18n import LANDING_LANGS
from test_platform import env, signup  # noqa: F401 — фикстура и помощник регистрации


def test_texts_in_every_landing_language():
    for lang in LANDING_LANGS:
        for key in limits.TEXT:
            assert lang in limits.TEXT[key], f"{key}: нет перевода {lang}"
        assert limits.limit_line("voice", "EUR", lang) and limits.overage_note("USD", lang)


def test_limit_lines_and_overage():
    assert limits.limit_line("pro", "EUR", "en") == "500 conversations/month"
    assert limits.limit_line("voice", "EUR", "ru") == "1 000 разговоров в месяц · 300 минут звонков"
    assert limits.limit_line("trial", "EUR", "en") == ""
    assert limits.overage_cost("pro", "EUR", 520, 50) == (20, 0, 3.0)  # минуты не входят в «Бизнес»
    assert limits.overage_cost("voice", "USD", 1500, 1010) == (0, 10, 3.0)
    assert limits.money(0.15, "EUR", "de") == "€0,15" and limits.money(0.15, "USD", "de") == "$0.15"


def chat(http, sid, msg="Hola"):
    return http.post("/api/b/nails-by-ana/chat", json={"session_id": sid, "message": msg, "language": "es"})


def test_conversations_counted_once_per_session(env):  # noqa: F811
    http, repo = env["http"], env["repo"]
    signup(http)
    tid = repo.by_slug("nails-by-ana").id
    chat(http, "a")
    chat(http, "a", "¿Y el sábado?")
    chat(http, "b")
    assert repo.month_usage(tid)["conversations"] == 2
    repo.add_voice_seconds(tid, 61)
    assert repo.month_usage(tid)["minutes"] == 2


def test_dashboard_shows_usage_and_overage(env):  # noqa: F811
    http, repo = env["http"], env["repo"]
    signup(http)
    tid = repo.by_slug("nails-by-ana").id
    assert "Пробный период: без месячного лимита" in http.get("/app?lang=ru").text
    repo.set(tid, plan="basic")
    for _ in range(205):
        repo.count_conversation(tid)
    page = http.get("/app?lang=ru").text
    assert "205</b> / 200" in page and "Сверх тарифа: 5 разговоров" in page and "€0,75" in page
    assert "200 разговоров в месяц" in http.get("/app/billing?lang=ru").text


def test_hard_cap_and_alerts(env, monkeypatch):  # noqa: F811
    http, repo, client = env["http"], env["repo"], env["client"]
    signup(http)
    tid = repo.by_slug("nails-by-ana").id
    repo.set(tid, plan="basic")
    sent = []

    async def fake_send(to, subject, text, html=None):
        sent.append(subject)
    monkeypatch.setattr(env["mailer"], "send", fake_send)
    repo.db.execute("UPDATE users SET email_verified_at='2026-01-01'")
    for _ in range(159):
        repo.count_conversation(tid)
    chat(http, "x1")  # 160 = 80%
    chat(http, "x2")  # 161 — повторно за 80% не пишем
    assert len(sent) == 1 and "80%" in sent[0]
    for _ in range(600 - 161 - 1):
        repo.count_conversation(tid)
    chat(http, "x3")  # 600 = 3× лимита → ещё отвечает
    n = len(client.calls)
    r = chat(http, "x4")  # 601-й разговор не начинается
    assert r.json()["ended"] and len(client.calls) == n
    assert any("100%" in s for s in sent)


def test_operator_sees_tenant_overage(env):  # noqa: F811
    from test_accounts import make_operator
    http, repo = env["http"], env["repo"]
    signup(http)
    tid = repo.by_slug("nails-by-ana").id
    repo.set(tid, plan="pro")
    for _ in range(510):
        repo.count_conversation(tid)
    make_operator(env)
    page = http.get(f"/ops/t/{tid}?lang=en").text
    assert "510</b> / 500" in page and "10 conversations" in page
