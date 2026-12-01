"""Проверка файла перевода app/locales/<код>.py: все ключи на месте, плейсхолдеры совпадают.

    python3 tools/check_locale.py de
"""
from __future__ import annotations

import importlib
import re
import string
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import i18n, landing_texts, legal, mailer, niches  # noqa: E402

errors: list[str] = []


def fields(s: str) -> set[str]:
    return {f for _, f, _, _ in string.Formatter().parse(s) if f}


def tags(s: str) -> list[str]:
    return sorted(re.findall(r"</?[a-z]+", s))


def compare(where: str, src: dict, dst: dict, src_lang: str = "en") -> None:
    for key, val in src.items():
        ref = val.get(src_lang) if isinstance(val, dict) and src_lang else val
        if key not in dst:
            errors.append(f"{where}: нет ключа {key!r}")
            continue
        got = dst[key]
        if type(got) is not type(ref):
            errors.append(f"{where}[{key!r}]: тип {type(got).__name__}, нужен {type(ref).__name__}")
            continue
        if isinstance(ref, str):
            if fields(ref) != fields(got):
                errors.append(f"{where}[{key!r}]: плейсхолдеры {fields(got)} ≠ {fields(ref)}")
            if tags(ref) != tags(got):
                errors.append(f"{where}[{key!r}]: HTML-теги {tags(got)} ≠ {tags(ref)}")
    for key in dst:
        if key not in src:
            errors.append(f"{where}: лишний ключ {key!r}")


def main(code: str) -> int:
    mod = importlib.import_module(f"app.locales.{code}")
    compare("UI", i18n.UI, mod.UI)
    compare("LANDING", landing_texts.LANDING, mod.LANDING)
    compare("NICHE_LABELS", {k: v["label"]["en"] for k, v in niches.NICHES.items()}, mod.NICHE_LABELS, src_lang="")
    for kind in ("verify", "reset"):
        compare(f"EMAILS[{kind}]", mailer.EMAILS[kind]["en"], mod.EMAILS[kind], src_lang="")
    assert isinstance(mod.LABEL, str) and mod.LABEL
    assert len(mod.CONSENT) == 4, "CONSENT: 4 строки"
    chat_keys = {"hello", "ph", "note", "err", "end", "booked", "cancelled", "cb"}
    if set(mod.CHAT) != chat_keys:
        errors.append(f"CHAT: ключи {set(mod.CHAT)} ≠ {chat_keys}")
    if "{BOT}" not in mod.CHAT.get("hello", ""):
        errors.append("CHAT['hello'] должен содержать {BOT}")
    for name in ("FALLBACK", "WA_NON_TEXT", "PLACEHOLDER", "ADDRESS_TAKEN", "LEGAL_UPDATED", "LEGAL_DRAFT"):
        if not isinstance(getattr(mod, name, None), str):
            errors.append(f"{name}: нужна строка")
    if set(mod.LEGAL_TITLES) != set(legal.PAGES):
        errors.append("LEGAL_TITLES: нужны ключи " + ", ".join(legal.PAGES))
    if len(mod.SUBPROCESSORS) != len(legal.SUBPROCESSORS["en"]):
        errors.append("SUBPROCESSORS: другое число строк, чем в en")
    if len(mod.COOKIES) != len(legal.COOKIES["en"]) or any(len(r) != 4 for r in mod.COOKIES):
        errors.append("COOKIES: нужно столько же строк, как в en, по 4 поля")
    if len(mod.COOKIE_HEAD) != 4:
        errors.append("COOKIE_HEAD: 4 поля")
    c = {"name": "ACME SL", "tax_id": "B123", "address": "Calle 1, Madrid", "email": "a@b.c", "country": "España", "eu_rep": "X"}
    for page in legal.PAGES:
        try:
            secs = mod.legal_sections(page, c)
        except Exception as e:  # noqa: BLE001
            errors.append(f"legal_sections({page!r}): {e!r}")
            continue
        en = legal._sections("en", page, c)
        if len(secs) != len(en):
            errors.append(f"legal_sections({page!r}): {len(secs)} разделов, в en {len(en)}")
        for i, (h, ps) in enumerate(secs):
            if not isinstance(h, str) or not isinstance(ps, list) or not all(isinstance(p, str) for p in ps):
                errors.append(f"legal_sections({page!r})[{i}]: формат (заголовок, [абзацы])")
            elif i < len(en) and len(ps) != len(en[i][1]):
                errors.append(f"legal_sections({page!r})[{i}]: {len(ps)} абзацев, в en {len(en[i][1])}")
    for e in errors:
        print("✗", e)
    print("OK" if not errors else f"{len(errors)} ошибок")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
