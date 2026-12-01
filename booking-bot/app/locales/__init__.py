"""Переводы интерфейса на дополнительные языки: один модуль на язык (de, nl, fi, fr, it, pt).

Каждый модуль содержит готовые строки (UI, LANDING, письма, юридические страницы и т. д.).
install() один раз раскладывает их по общим словарям, чтобы остальной код работал
с новыми языками так же, как с ru/en/es: t(key, "de"), LANDING[key]["de"], legal.sections("de", ...).
Проверка полноты перевода: python3 tools/check_locale.py <код>.
"""
from __future__ import annotations

import importlib

EXTRA_LANGS = ["de", "nl", "fi", "fr", "it", "pt"]

# Тексты, которые нужны шаблонам напрямую (чат-виджет и баннер cookie)
CHAT: dict[str, dict[str, str]] = {}
CONSENT: dict[str, list[str]] = {}
ADDRESS_TAKEN: dict[str, str] = {}

_installed = False


def install() -> list[str]:
    """Подключает все найденные переводы. Возвращает список подключённых языков."""
    global _installed
    from .. import agent, i18n, landing_texts, legal, mailer, niches
    from ..channels import whatsapp

    if _installed:
        return [code for code in EXTRA_LANGS if code in i18n.UI_LANGS]
    added = []
    for code in EXTRA_LANGS:
        try:
            mod = importlib.import_module(f"{__name__}.{code}")
        except ModuleNotFoundError:
            continue
        for key, text in mod.UI.items():
            if key in i18n.UI:
                i18n.UI[key][code] = text
        for key, text in mod.LANDING.items():
            if key in landing_texts.LANDING:
                landing_texts.LANDING[key][code] = text
        for key, label in mod.NICHE_LABELS.items():
            if key in niches.NICHES:
                niches.NICHES[key]["label"][code] = label
        for kind, tpl in mod.EMAILS.items():
            if kind in mailer.EMAILS:
                mailer.EMAILS[kind][code] = tpl
        legal.TITLES[code] = mod.LEGAL_TITLES
        legal.UPDATED[code] = mod.LEGAL_UPDATED
        legal.DRAFT[code] = mod.LEGAL_DRAFT
        legal.SUBPROCESSORS[code] = mod.SUBPROCESSORS
        legal.COOKIES[code] = mod.COOKIES
        legal.COOKIE_HEAD[code] = mod.COOKIE_HEAD
        legal.PLACEHOLDER[code] = mod.PLACEHOLDER
        legal.EXTRA_SECTIONS[code] = mod.legal_sections
        CHAT[code] = mod.CHAT
        CONSENT[code] = [*mod.CONSENT, f"/cookies?lang={code}"]
        agent.FALLBACK_TEXT[code] = mod.FALLBACK
        whatsapp.NON_TEXT_REPLY[code] = mod.WA_NON_TEXT
        ADDRESS_TAKEN[code] = mod.ADDRESS_TAKEN
        for lst in (i18n.UI_LANGS, i18n.LANDING_LANGS, legal.LEGAL_LANGS):
            if code not in lst:
                lst.append(code)
        i18n.LANG_LABELS[code] = mod.LABEL
        added.append(code)
    _installed = True
    return added
