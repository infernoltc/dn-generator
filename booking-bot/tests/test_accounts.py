"""Подтверждение email, восстановление пароля, панель оператора, миграция старой базы."""
import re
import sqlite3
from datetime import timedelta

from test_platform import csrf_from, env, signup  # noqa: F401  (фикстура env)

from app.db import Database
from app.tenants import now_utc


def link_from(mailer, kind):
    msg = mailer.outbox[-1]
    m = re.search(rf"https://bot\.example/{kind}\?token=([\w-]+)", msg["text"])
    assert m, msg
    return f"/{kind}?token={m.group(1)}", msg


def test_signup_sends_verification_and_link_works_once(env):
    http, mailer, repo = env["http"], env["mailer"], env["repo"]
    signup(http)
    path, msg = link_from(mailer, "verify")
    assert msg["to"] == "ana@example.com" and "Nails by Ana" in msg["text"]
    assert "ana@example.com" in http.get("/app").text  # баннер «подтвердите email»
    r = http.get(path)
    assert r.headers["location"] == "/app?flash=verified"
    assert repo.user_by_email("ana@example.com")["email_verified_at"]
    assert "ana@example.com" not in http.get("/app").text
    assert http.get(path).status_code == 400  # повторно ссылка не работает


def test_resend_invalidates_old_link(env):
    http, mailer, repo = env["http"], env["mailer"], env["repo"]
    signup(http)
    old, _ = link_from(mailer, "verify")
    token = csrf_from(http, "/app")
    assert http.post("/app/verify/resend", data={"csrf": token}).headers["location"] == "/app?flash=resent"
    new, _ = link_from(mailer, "verify")
    assert old != new and http.get(old).status_code == 400 and http.get(new).status_code == 303


def test_forgot_password_does_not_reveal_accounts(env):
    http, mailer = env["http"], env["mailer"]
    signup(http)
    n = len(mailer.outbox)
    r1 = http.post("/forgot", data={"email": "nobody@example.com"})
    r2 = http.post("/forgot", data={"email": "ana@example.com"})
    assert r1.status_code == r2.status_code == 200
    assert "Check your inbox" in r1.text and "Check your inbox" in r2.text
    assert len(mailer.outbox) == n + 1 and mailer.outbox[-1]["to"] == "ana@example.com"


def test_reset_password_logs_out_everywhere(env):
    http, mailer = env["http"], env["mailer"]
    signup(http)
    assert http.get("/app").status_code == 200
    http.post("/forgot", data={"email": "ana@example.com"})
    path, _ = link_from(mailer, "reset")
    assert http.get(path).status_code == 200
    token = path.split("token=")[1]
    assert http.post("/reset", data={"token": token, "password": "short"}).status_code == 400
    old_cookie = http.cookies.get("cb_session")
    r = http.post("/reset", data={"token": token, "password": "brand-new-pass"})
    assert r.headers["location"] == "/login?reset=1"
    # старая сессия (например, на чужом устройстве) больше не действует
    http.cookies.set("cb_session", old_cookie)
    assert http.get("/app").status_code == 303
    http.cookies.clear()
    assert http.post("/login", data={"email": "ana@example.com", "password": "supersecret"}).status_code == 400
    assert http.post("/login", data={"email": "ana@example.com", "password": "brand-new-pass"}).status_code == 303
    assert http.get("/app").status_code == 200
    # ссылка одноразовая
    assert http.post("/reset", data={"token": token, "password": "another-pass1"}).status_code == 400


def test_expired_reset_link(env):
    http, repo = env["http"], env["repo"]
    signup(http)
    user = repo.user_by_email("ana@example.com")
    raw = repo.create_token(user["id"], "reset", timedelta(seconds=-1))
    assert http.get(f"/reset?token={raw}").status_code == 400


def make_operator(env):
    http, repo = env["http"], env["repo"]
    http.cookies.clear()
    signup(http, email="boss@citabot.example", name="Operator HQ", niche="other")
    repo.mark_verified(repo.user_by_email("boss@citabot.example")["id"])


def test_ops_hidden_from_regular_users(env):
    http = env["http"]
    signup(http)
    assert http.get("/ops").status_code == 404
    assert "/ops" not in http.get("/app").text


def test_operator_manages_businesses(env):
    http, repo, mailer = env["http"], env["repo"], env["mailer"]
    signup(http)  # ana
    signup(http, email="bob@example.com", name="Bob Garage", niche="auto", country="DE", langs="de, en")
    make_operator(env)
    page = http.get("/ops")
    assert page.status_code == 200 and "Nails by Ana" in page.text and "Bob Garage" in page.text
    assert "Bob Garage" in http.get("/ops?q=bob@").text and "Nails by Ana" not in http.get("/ops?q=bob@").text
    ana = repo.by_slug("nails-by-ana")
    token = csrf_from(http, f"/ops/t/{ana.id}")

    # тариф и продление пробного
    repo.set(ana.id, plan="expired", trial_ends_at=(now_utc() - timedelta(days=3)).isoformat())
    http.post(f"/ops/t/{ana.id}/plan", data={"csrf": token, "plan": "expired", "extend_days": "7"})
    ana = repo.get(ana.id)
    assert ana.plan == "trial" and 6 <= ana.trial_days_left <= 8
    http.post(f"/ops/t/{ana.id}/plan", data={"csrf": token, "plan": "pro", "extend_days": ""})
    assert repo.get(ana.id).plan == "pro"

    # номера: закрепляются и не могут дублироваться
    r = http.post(f"/ops/t/{ana.id}/numbers", data={"csrf": token, "wa_phone_number_id": "PN1", "voice_number": "+34 911 000 111"})
    assert r.headers["location"].endswith("flash=saved")
    assert repo.get(ana.id).voice_number == "+34911000111"
    bob = repo.by_slug("bob-garage")
    r = http.post(f"/ops/t/{bob.id}/numbers", data={"csrf": token, "wa_phone_number_id": "PN1", "voice_number": ""})
    assert r.headers["location"].endswith("error=taken") and repo.get(bob.id).wa_phone_number_id is None

    # действия с владельцем
    n = len(mailer.outbox)
    http.post(f"/ops/t/{bob.id}/owner", data={"csrf": token, "action": "reset"})
    assert len(mailer.outbox) == n + 1 and mailer.outbox[-1]["to"] == "bob@example.com" and "Passwort" not in mailer.outbox[-1]["text"]
    http.post(f"/ops/t/{bob.id}/owner", data={"csrf": token, "action": "verify"})
    assert repo.user_by_email("bob@example.com")["email_verified_at"]

    # журнал и статистика
    actions = [l["action"] for l in repo.ops_log()]
    assert {"plan", "numbers", "owner_reset", "owner_verify"} <= set(actions)
    assert "boss@citabot.example" in http.get(f"/ops/t/{ana.id}").text
    stats = repo.platform_stats()
    assert stats["pro"] == 1 and stats["mrr_eur"] == 79


def test_ops_requires_csrf(env):
    http, repo = env["http"], env["repo"]
    signup(http)
    make_operator(env)
    ana = repo.by_slug("nails-by-ana")
    assert http.post(f"/ops/t/{ana.id}/plan", data={"plan": "pro"}).status_code == 403
    assert repo.get(ana.id).plan == "trial"


def test_old_database_is_migrated(tmp_path):
    path = tmp_path / "old.sqlite3"
    con = sqlite3.connect(path)
    con.execute("CREATE TABLE users (id TEXT PRIMARY KEY, email TEXT UNIQUE NOT NULL, password_hash TEXT NOT NULL,"
                " tenant_id TEXT NOT NULL, created_at TEXT NOT NULL)")
    con.execute("INSERT INTO users VALUES ('u1','a@b.c','x','t1','2026-01-01')")
    con.commit(); con.close()
    db = Database(path)
    row = db.one("SELECT email_verified_at, session_version FROM users WHERE id='u1'")
    assert row["email_verified_at"] is None and row["session_version"] == 0


def test_test_mode_skips_email_verification(tmp_path):
    from fastapi.testclient import TestClient
    from app.config import Settings
    from app.db import Database
    from app.mailer import Mailer
    from app.server import create_app
    from conftest import FakeClient
    mailer = Mailer(host="")
    app = create_app(settings=Settings(secret_key="t", insecure_cookies="1", skip_email_verification="1",
                                       operator_emails="boss@citabot.example"),
                     db=Database(":memory:"), client=FakeClient(), mailer=mailer)
    http = TestClient(app, follow_redirects=False)
    signup(http, email="boss@citabot.example", name="HQ", niche="other")
    assert mailer.outbox == []  # письмо не отправлялось
    assert app.state.repo.user_by_email("boss@citabot.example")["email_verified_at"]
    assert http.get("/ops").status_code == 200  # оператор сразу получает панель
