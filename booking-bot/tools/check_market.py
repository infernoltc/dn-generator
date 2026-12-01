"""Проверка рекламного рынка app/ad_markets/<код>.py: структура как у испанских лендингов, лимиты Google Ads.

    python3 tools/check_market.py de
"""
from __future__ import annotations

import importlib
import string
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import ad_landings  # noqa: E402
from app.niches import NICHES  # noqa: E402

errors: list[str] = []
ES_SLUGS = ["peluquerias", "barberias", "clinicas-dentales", "fisioterapia", "talleres"]


def same_shape(where: str, ref, got) -> None:
    if type(ref) is not type(got) and not (isinstance(ref, (list, tuple)) and isinstance(got, (list, tuple))):
        errors.append(f"{where}: тип {type(got).__name__}, нужен {type(ref).__name__}")
        return
    if isinstance(ref, dict):
        if set(ref) != set(got):
            errors.append(f"{where}: ключи {sorted(set(got) ^ set(ref))} отличаются")
        for k in ref:
            if k in got:
                same_shape(f"{where}.{k}", ref[k], got[k])
    elif isinstance(ref, tuple) and len(ref) != len(got):
        errors.append(f"{where}: {len(got)} полей, нужно {len(ref)}")
    elif isinstance(ref, str):
        rf = {f for _, f, _, _ in string.Formatter().parse(ref) if f}
        gf = {f for _, f, _, _ in string.Formatter().parse(got) if f}
        if rf != gf:
            errors.append(f"{where}: плейсхолдеры {gf} ≠ {rf}")


def main(code: str) -> int:
    mod = importlib.import_module(f"app.ad_markets.{code}")
    same_shape("COMMON", ad_landings.COMMON["es"], mod.COMMON)
    same_shape("UI_EXTRA", ad_landings.UI_EXTRA["es"], mod.UI_EXTRA)
    if not 2 <= len(mod.LANDINGS) <= 5:
        errors.append("LANDINGS: нужно 2–5 лендингов")
    ref_page, ref_extra = ad_landings.LANDINGS["peluquerias"], ad_landings.EXTRA["peluquerias"]
    for slug, page in mod.LANDINGS.items():
        if not slug.startswith(f"{code}-") or not slug.replace("-", "").isalnum() or slug != slug.lower():
            errors.append(f"{slug}: адрес должен начинаться с '{code}-', латиница в нижнем регистре и дефисы")
        if slug in ad_landings.LANDINGS and ad_landings.LANDINGS[slug] is not page:
            errors.append(f"{slug}: такой адрес уже есть")
        if set(page) - {"currency"} != set(ref_page):
            errors.append(f"LANDINGS[{slug}]: ключи {sorted(set(page) ^ set(ref_page))}")
        if page.get("lang") != code:
            errors.append(f"LANDINGS[{slug}]: lang должен быть {code!r}")
        if page.get("niche") not in NICHES:
            errors.append(f"LANDINGS[{slug}]: niche из {list(NICHES)}")
        for role, _ in page.get("chat", []):
            if role not in ("u", "b"):
                errors.append(f"LANDINGS[{slug}].chat: роли только 'u' и 'b'")
        if slug not in mod.EXTRA:
            errors.append(f"EXTRA: нет {slug}")
        else:
            same_shape(f"EXTRA[{slug}]", ref_extra, mod.EXTRA[slug])
    c = mod.CAMPAIGN
    for k in ("name", "budget", "geo", "lang", "negatives", "groups"):
        if k not in c:
            errors.append(f"CAMPAIGN: нет {k}")
    slugs_in_ads = set()
    for g in c.get("groups", []):
        slugs_in_ads.add(g.get("slug"))
        if g.get("slug") not in mod.LANDINGS:
            errors.append(f"CAMPAIGN группа {g.get('name')}: slug не из LANDINGS")
        errors.extend(f"H>30 {g['name']}: {h} ({len(h)})" for h in g["h"] if len(h) > 30)
        errors.extend(f"D>90 {g['name']}: {d} ({len(d)})" for d in g["d"] if len(d) > 90)
        errors.extend(f"path>15 {g['name']}: {p}" for p in g["path"] if len(p) > 15)
        if len(g["path"]) != 2:
            errors.append(f"{g['name']}: path — ровно 2 части")
        if not 8 <= len(g["h"]) <= 15 or not 3 <= len(g["d"]) <= 4:
            errors.append(f"{g['name']}: заголовков 8–15, описаний 3–4")
        if len(g["kw"]) < 4:
            errors.append(f"{g['name']}: ключевых слов минимум 4")
    if slugs_in_ads != set(mod.LANDINGS):
        errors.append("CAMPAIGN: нужна группа объявлений на каждый лендинг")
    for e in errors:
        print("✗", e)
    print("OK" if not errors else f"{len(errors)} ошибок")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
