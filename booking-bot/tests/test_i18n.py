"""Новые языки (de/nl/fi/fr/it/pt) и цены по региону на главной."""
import pytest
from markupsafe import escape

from app import legal
from app.i18n import LANDING_LANGS, UI_LANGS, t
from app.locales import EXTRA_LANGS
from test_platform import env, signup  # noqa: F401  (фикстура и помощник)

NEW = ["de", "nl", "fi", "fr", "it", "pt"]


def test_all_new_languages_installed():
    for code in NEW:
        assert code in EXTRA_LANGS and code in UI_LANGS and code in LANDING_LANGS and code in legal.LEGAL_LANGS
    assert t("login", "de") != t("login", "en")


@pytest.mark.parametrize("code", NEW)
def test_landing_and_legal_pages_render(env, code):  # noqa: F811
    http = env["http"]
    page = http.get(f"/?lang={code}")
    assert page.status_code == 200 and f'lang="{code}"' in page.text
    for p in legal.PAGES:
        r = http.get(f"/{p}?lang={code}")
        assert r.status_code == 200, (code, p)
        assert str(escape(legal.TITLES[code][p])) in r.text


def test_landing_shows_eur_and_usd_prices(env):  # noqa: F811
    page = env["http"].get("/?lang=en").text
    assert "€29" in page and "€79" in page and "€199" in page
    assert "$49" in page and "$129" in page and "$249" in page
    assert 'data-region="us"' in page and "Phone + Chat" in page
    assert 'class="region"' not in page, "регион не должен переключаться вручную"
    assert 'var lang = "en"' in env["http"].get("/?lang=en").text


def test_region_us_preselects_usa_on_signup(env):  # noqa: F811
    http = env["http"]
    assert 'value="US" selected' in http.get("/signup?region=us").text
    assert 'value="ES" selected' in http.get("/signup", headers={"accept-language": "es-ES"}).text


def test_dashboard_in_german(env):  # noqa: F811
    http = env["http"]
    signup(http)
    page = http.get("/app/channels?lang=de").text
    assert t("ch_fwd", "de") in page


@pytest.mark.parametrize("code", ["es", "en", "ru"] + NEW)
def test_privacy_has_google_limited_use(env, code):  # noqa: F811
    page = env["http"].get(f"/privacy?lang={code}").text
    assert "Limited Use" in page or "uso limitado" in page
    assert "myaccount.google.com/permissions" in page
