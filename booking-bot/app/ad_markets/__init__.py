"""Рекламные рынки ЕС: один модуль на страну/язык (de, nl, fi, fr, it, pt).

В модуле: COMMON и UI_EXTRA (общие тексты лендингов на языке рынка), LANDINGS и EXTRA
(лендинги ниш, адреса /l/<код>-<ниша>) и CAMPAIGN (кампания Google Ads для marketing/google_ads.py).
Проверка: python3 tools/check_market.py <код>.
"""
from __future__ import annotations

import importlib

MARKETS = ["de", "nl", "fi", "fr", "it", "pt"]


def load() -> dict[str, object]:
    found = {}
    for code in MARKETS:
        try:
            found[code] = importlib.import_module(f"{__name__}.{code}")
        except ModuleNotFoundError:
            continue
    return found
