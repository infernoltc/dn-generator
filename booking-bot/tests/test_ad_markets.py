"""Рекламные лендинги и кампании рынков ЕС (de/nl/fi/fr/it/pt)."""
import pytest

from app.ad_landings import LANDINGS
from app.ad_markets import MARKETS, load
from test_platform import env  # noqa: F401  (фикстура)

MODS = load()
SLUGS = [slug for mod in MODS.values() for slug in mod.LANDINGS]


def test_all_markets_present():
    assert set(MODS) == set(MARKETS)
    for code, mod in MODS.items():
        assert all(slug.startswith(code + "-") and slug in LANDINGS for slug in mod.LANDINGS)


@pytest.mark.parametrize("slug", SLUGS)
def test_market_landing_renders(env, slug):  # noqa: F811
    r = env["http"].get(f"/l/{slug}")
    assert r.status_code == 200
    page = LANDINGS[slug]
    assert f'lang="{page["lang"]}"' in r.text
    assert "€29" in r.text or "29" in r.text
    assert "Телефон" not in r.text


def test_google_ads_includes_markets():
    import importlib.util
    from pathlib import Path
    spec = importlib.util.spec_from_file_location("gads", Path(__file__).parent.parent / "marketing" / "google_ads.py")
    gads = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gads)
    names = {c["name"] for c in gads.CAMPAIGNS}
    for mod in MODS.values():
        assert mod.CAMPAIGN["name"] in names
    assert gads.check_limits() == []
