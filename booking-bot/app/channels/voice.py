"""Телефонный канал через Twilio Programmable Voice (распознавание и синтез речи — на стороне Twilio).

Схема звонка:
  /voice/incoming  → приветствие + выбор языка (1 español, 2 English, 3 русский, 4 Deutsch, 5 català)
  /voice/lang      → приветствие на выбранном языке с раскрытием ИИ, слушаем пациента
  /voice/turn      → получили фразу, запускаем бота в фоне, говорим "un momento"
  /voice/poll      → ждём ответ бота (без риска упереться в 15-секундный таймаут Twilio)

Для продакшена с минимальной задержкой стоит перейти на потоковый вариант
(Twilio ConversationRelay / Media Streams + потоковый STT/TTS), логика бота та же.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
from xml.sax.saxutils import escape

from ..config import Clinic

# язык → (код распознавания Twilio, голос синтеза)
VOICES = {
    "es": ("es-ES", "Polly.Lucia-Neural"),
    "en": ("en-GB", "Polly.Amy-Neural"),
    "ru": ("ru-RU", "Polly.Tatyana"),
    "de": ("de-DE", "Polly.Vicki-Neural"),
    "ca": ("ca-ES", "Google.ca-ES-Standard-A"),  # у Amazon Polly нет каталанского, берём голос Google
}
MENU_ORDER = ["es", "en", "ru", "de", "ca"]

MENU_TEXT = {
    "es": "Para español, pulse 1.",
    "en": "For English, press 2.",
    "ru": "Для русского языка нажмите 3.",
    "de": "Für Deutsch drücken Sie 4.",
    "ca": "Per a català, premeu 5.",
}

GREETING = {
    "es": "Hola, le atiende {bot}, la asistente virtual con inteligencia artificial de {clinic}. "
          "Puedo darle cita, cambiarla o anularla. ¿En qué puedo ayudarle?",
    "en": "Hello, this is {bot}, the AI virtual assistant of {clinic}. "
          "I can book, change or cancel an appointment. How can I help you?",
    "ru": "Здравствуйте, это {bot}, виртуальный ассистент клиники {clinic} на основе искусственного интеллекта. "
          "Я могу записать вас на приём, перенести или отменить запись. Чем могу помочь?",
    "de": "Hallo, hier ist {bot}, die KI-Assistentin von {clinic}. "
          "Ich kann Termine vereinbaren, verschieben oder absagen. Wie kann ich Ihnen helfen?",
    "ca": "Hola, us atén {bot}, l'assistent virtual amb intel·ligència artificial de {clinic}. "
          "Puc donar-vos cita, canviar-la o anul·lar-la. En què us puc ajudar?",
}

WAIT_TEXT = {"es": "Un momento, por favor.", "en": "One moment, please.",
             "ru": "Одну секунду.", "de": "Einen Moment, bitte.",
             "ca": "Un moment, si us plau."}
NO_INPUT_TEXT = {"es": "¿Sigue ahí? No le he oído.", "en": "Are you still there? I didn't hear you.",
                 "ru": "Вы меня слышите? Я ничего не расслышала.", "de": "Sind Sie noch da? Ich habe Sie nicht gehört.",
                 "ca": "Encara hi sou? No us he sentit."}
BYE_TEXT = {"es": "Gracias por llamar. Hasta pronto.", "en": "Thank you for calling. Goodbye.",
            "ru": "Спасибо за звонок. До свидания.", "de": "Danke für Ihren Anruf. Auf Wiederhören.",
            "ca": "Gràcies per trucar. Fins aviat."}


def available_languages(clinic: Clinic) -> list[str]:
    return [lang for lang in MENU_ORDER if lang in clinic.languages] or ["es"]


def greeting_for(clinic: Clinic, lang: str) -> str:
    return GREETING.get(lang, GREETING["es"]).format(bot=clinic.bot_name, clinic=clinic.name)


def _say(text: str, lang: str) -> str:
    _, voice = VOICES.get(lang, VOICES["es"])
    return f'<Say voice="{voice}">{escape(text)}</Say>'


def twiml(*parts: str) -> str:
    return '<?xml version="1.0" encoding="UTF-8"?><Response>' + "".join(parts) + "</Response>"


def menu_twiml(clinic: Clinic) -> str:
    langs = available_languages(clinic)
    if len(langs) == 1:
        return twiml(f'<Redirect method="POST">/voice/lang?lang={langs[0]}</Redirect>')
    says = "".join(_say(MENU_TEXT[lang], lang) for lang in langs)
    return twiml(
        f'<Gather input="dtmf" numDigits="1" timeout="4" action="/voice/lang" method="POST">{says}</Gather>',
        # нет выбора → испанский
        f'<Redirect method="POST">/voice/lang?lang={langs[0]}</Redirect>',
    )


def lang_from_digit(clinic: Clinic, digit: str | None) -> str:
    """Цифра из меню → язык. Неизвестная цифра или её отсутствие → первый язык клиники."""
    langs = available_languages(clinic)
    if digit and digit.isdigit() and 1 <= int(digit) <= len(MENU_ORDER):
        candidate = MENU_ORDER[int(digit) - 1]
        if candidate in langs:
            return candidate
    return langs[0]


def gather_twiml(text: str, lang: str, retries: int = 0) -> str:
    """Произносим текст и слушаем ответ (пациент может перебить бота)."""
    code, _ = VOICES.get(lang, VOICES["es"])
    return twiml(
        f'<Gather input="speech" language="{code}" speechTimeout="auto" timeout="6" '
        f'action="/voice/turn?lang={lang}&amp;retries={retries}" method="POST" actionOnEmptyResult="true">'
        f"{_say(text, lang)}</Gather>",
    )


def wait_twiml(lang: str, first: bool) -> str:
    parts = [_say(WAIT_TEXT.get(lang, WAIT_TEXT["es"]), lang)] if first else []
    parts += ['<Pause length="1"/>', f'<Redirect method="POST">/voice/poll?lang={lang}</Redirect>']
    return twiml(*parts)


def hangup_twiml(text: str | None, lang: str) -> str:
    return twiml(_say(text, lang) if text else "", "<Hangup/>")


def no_input_text(lang: str) -> str:
    return NO_INPUT_TEXT.get(lang, NO_INPUT_TEXT["es"])


def bye_text(lang: str) -> str:
    return BYE_TEXT.get(lang, BYE_TEXT["es"])


def valid_twilio_signature(auth_token: str, url: str, params: dict[str, str], signature: str) -> bool:
    """Проверка заголовка X-Twilio-Signature (чтобы никто кроме Twilio не дёргал вебхук)."""
    payload = url + "".join(k + params[k] for k in sorted(params))
    digest = hmac.new(auth_token.encode(), payload.encode(), hashlib.sha1).digest()
    return hmac.compare_digest(base64.b64encode(digest).decode(), signature or "")
