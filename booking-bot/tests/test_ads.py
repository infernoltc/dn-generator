"""Рекламные лендинги, запоминание источника, Google Ads только после согласия на cookie."""
import re

import pytest
from fastapi.testclient import TestClient

from app.ad_landings import LANDINGS
from app.config import Settings
from app.db import Database
from app.mailer import Mailer
from app.server import create_app
from conftest import FakeClient
from test_platform import env, signup  # noqa: F401


def make(ads_id=""):
    settings = Settings(secret_key="t", public_base_url="https://bot.example", insecure_cookies="1",
                        google_ads_id=ads_id, google_ads_conversion_label="CONV123" if ads_id else "")
    app = create_app(settings=settings, db=Database(":memory:"), client=FakeClient(), mailer=Mailer(host=""))
    return app, TestClient(app, follow_redirects=False)


@pytest.mark.parametrize("slug", list(LANDINGS))
def test_every_landing_renders(env, slug):
    page = LANDINGS[slug]
    r = env["http"].get(f"/l/{slug}")
    assert r.status_code == 200
    assert f'<html lang="{page["lang"]}">' in r.text
    assert page["h1"].replace("'", "&#39;") in r.text or page["h1"] in r.text
    assert f'/signup?niche={page["niche"]}' in r.text
    price = f"${page['prices']['basic']}" if page.get("currency") == "USD" else "€29"
    assert price in r.text  # цены: свои для США, для остальных — из тарифов платформы
    assert "googletagmanager" not in r.text  # тег рекламы не настроен — ничего не грузим


def test_unknown_landing_404(env):
    assert env["http"].get("/l/nope").status_code == 404


def test_signup_prefills_niche_from_landing(env):
    r = env["http"].get("/signup?niche=barber&lang=es")
    assert re.search(r'<option value="barber"\s+selected', r.text)


def test_ad_source_saved_on_signup_and_visible_to_operator(env):
    http, repo = env["http"], env["repo"]
    # без согласия на cookie метка источника не ставится
    http.get("/l/peluquerias?utm_source=google&gclid=nope")
    assert "cb_src" not in http.cookies
    # после «Принять» (баннер ставит cb_consent) — ставится
    http.cookies.set("cb_consent", "granted")
    http.get("/l/peluquerias?utm_source=google&utm_campaign=es-peluquerias&utm_term=chatbot+peluqueria&gclid=abc123")
    signup(http, email="salon@example.com", name="Salón Rosa", niche="hair")
    tenant = repo.by_slug("salon-rosa")
    assert "utm_source=google" in tenant.source and "gclid=abc123" in tenant.source
    assert "page=/l/peluquerias" in tenant.source
    assert repo.list_for_ops("es-peluquerias")[0]["name"] == "Salón Rosa"


def test_google_ads_tag_waits_for_consent():
    _, http = make(ads_id="AW-111")
    page = http.get("/l/clinicas-dentales").text
    assert 'id="cb-consent"' in page and "Aceptar" in page and "Rechazar" in page
    assert "'consent', 'default'" in page and "ad_storage: 'denied'" in page
    # сам скрипт Google не вставлен в HTML: он подгружается только после «Принять»
    assert '<script async src="https://www.googletagmanager.com' not in page


def test_conversion_fires_only_on_welcome_page():
    _, http = make(ads_id="AW-111")
    signup(http, email="x@example.com", name="Biz X", niche="other")
    welcome = http.get("/app/settings?welcome=1").text
    later = http.get("/app/settings").text
    assert 'FIRE = true' in welcome and '"CONV123"' in welcome
    assert 'FIRE = false' in later


def test_us_landing_uses_dollars(env):
    r = env["http"].get("/l/us-dental")
    assert "$49" in r.text and "$129" in r.text and "€" not in r.text
    assert "'en-US'" in r.text or '"en-US"' in r.text
    assert "911" in r.text


@pytest.mark.parametrize("page", ["privacy", "terms", "legal", "cookies"])
@pytest.mark.parametrize("lang", ["es", "en", "ru"])
def test_legal_pages(env, page, lang):
    r = env["http"].get(f"/{page}?lang={lang}")
    assert r.status_code == 200 and f'<html lang="{lang}">' in r.text
    assert "COMPANY_" in r.text  # реквизиты не заданы — видна пометка «черновик»


def test_legal_pages_use_company_details():
    settings = Settings(secret_key="t", company_name="Cita Labs SL", company_tax_id="B12345678",
                        company_address="Calle Mayor 1, Valencia", company_email="hola@citabot.example")
    app = create_app(settings=settings, db=Database(":memory:"), client=FakeClient(), mailer=Mailer(host=""))
    page = TestClient(app).get("/legal?lang=es").text
    assert "Cita Labs SL" in page and "B12345678" in page and "COMPANY_" not in page


def test_landings_link_legal_pages_and_show_consent(env):
    for path in ["/l/us-dental", "/l/peluquerias", "/?lang=ru"]:
        t = env["http"].get(path).text
        assert 'href="/privacy?lang=' in t and 'id="cb-consent"' in t


@pytest.mark.parametrize("theme", ["teal", "indigo", "terracotta", "forest", "night", "rose", "ocean", "graphite", "violet", "saffron"])
def test_landing_themes(env, theme):
    from app.themes import THEMES
    r = env["http"].get(f"/l/peluquerias?theme={theme}")
    assert r.status_code == 200 and f"--teal:{THEMES[theme]['light']['teal']}" in r.text


def test_unknown_theme_falls_back(env):
    from app.themes import THEMES
    assert f"--teal:{THEMES['ocean']['light']['teal']}" in env["http"].get("/l/peluquerias?theme=nope").text
    assert f"--teal:{THEMES['ocean']['light']['teal']}" in env["http"].get("/l/peluquerias").text  # по умолчанию «Океан»


@pytest.mark.parametrize("slug", list(LANDINGS))
def test_landing_explains_how_to_teach_the_bot(env, slug):
    from app.ad_landings import landing_context
    ctx = landing_context(slug)
    page = env["http"].get(f"/l/{slug}").text
    assert 'id="teach"' in page
    from markupsafe import escape
    assert str(escape(ctx["teach_t"])) in page or ctx["teach_t"] in page
    assert str(escape(ctx["teach_example"][0])) in page


@pytest.mark.parametrize("lang,phrase", [("ru", "Научите бота"), ("en", "Teach it"), ("es", "Enséñele"), ("ca", "Ensenyeu")])
def test_main_landing_has_teach_section(env, lang, phrase):
    assert phrase in env["http"].get(f"/?lang={lang}").text


def test_privacy_shows_eu_representative():
    settings = Settings(secret_key="t", company_name="Cita Labs LLC", company_tax_id="EIN 12-3456789",
                        company_address="Wilmington, DE, USA", company_email="hola@citabot.example", company_country="USA",
                        company_eu_rep="Ana Pérez (autónoma), Calle Mayor 1, Valencia, eu@citabot.example")
    app = create_app(settings=settings, db=Database(":memory:"), client=FakeClient(), mailer=Mailer(host=""))
    for lang, label in [("es", "Representante en la UE"), ("en", "EU representative"), ("ru", "Представитель в ЕС")]:
        page = TestClient(app).get(f"/privacy?lang={lang}").text
        assert label in page and "Calle Mayor 1" in page


def test_landing_sells_whatsapp_plan(env):
    """Калькулятор и цена под кнопкой — по тарифу с WhatsApp: в ЕС €79, в США уже базовый $49."""
    page = env["http"].get("/l/peluquerias").text
    assert re.search(r'CitaFox cuesta <b>€79/mes', page) or "€79/mes</b>" in page
    assert "Después, €79/mes" in page
    assert "&amp;plan=pro" in page or "&plan=pro" in page
    us = env["http"].get("/l/us-salons").text
    assert "Then $49/mo" in us


def test_salon_landing_links_salon_demo(env):
    page = env["http"].get("/l/peluquerias").text
    assert "/b/demo-salon?lang=es" in page
    r = env["http"].get("/b/demo-salon")
    assert r.status_code == 200 and "Lumière" in r.text


def test_catalan_landing_signs_up_in_spanish():
    from app.ad_landings import LANDINGS as L
    ca = [s for s, p in L.items() if p["lang"] == "ca"]
    if not ca:
        pytest.skip("нет каталанских лендингов")
    _, http = make()
    assert "lang=es" in http.get(f"/l/{ca[0]}").text


def test_chosen_plan_kept_through_signup(env):
    http, repo = env["http"], env["repo"]
    assert 'name="plan" value="pro"' in http.get("/signup?niche=hair&plan=pro").text
    assert 'name="plan"' not in http.get("/signup?plan=gold").text
    r = http.post("/signup", data={"email": "p@example.com", "password": "supersecret", "business_name": "Plan Salon",
                                   "niche": "hair", "country": "ES", "plan": "pro"})
    assert r.status_code == 303
    tenant = repo.by_slug("plan-salon")
    assert "plan=pro" in tenant.source
    billing = http.get("/app/billing").text
    assert "★" in billing
