"""Телефонный канал через Twilio Programmable Voice (распознавание и синтез речи — на стороне Twilio).

Схема звонка:
  /voice/incoming  → определяем бизнес по набранному номеру, меню языка (если языков несколько)
  /voice/lang      → приветствие на выбранном языке с раскрытием ИИ, слушаем клиента
  /voice/turn      → получили фразу, запускаем бота в фоне, говорим "один момент"
  /voice/poll      → ждём ответ бота (без риска упереться в 15-секундный таймаут Twilio)

Для минимальной задержки следующий шаг — потоковый вариант (Twilio ConversationRelay /
Media Streams + потоковый STT/TTS); логика бота та же.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
from xml.sax.saxutils import escape

from ..config import Business

# язык → (код распознавания, голос синтеза). Polly — где есть нейроголос, иначе Google.
VOICES = {
    "es": ("es-ES", "Polly.Lucia-Neural"),
    "en": ("en-GB", "Polly.Amy-Neural"),
    "ru": ("ru-RU", "Polly.Tatyana"),
    "de": ("de-DE", "Polly.Vicki-Neural"),
    "ca": ("ca-ES", "Google.ca-ES-Standard-A"),
    "fr": ("fr-FR", "Polly.Lea-Neural"),
    "it": ("it-IT", "Polly.Bianca-Neural"),
    "pt": ("pt-PT", "Polly.Ines-Neural"),
    "nl": ("nl-NL", "Polly.Laura-Neural"),
    "pl": ("pl-PL", "Polly.Ola-Neural"),
    "tr": ("tr-TR", "Polly.Burcu-Neural"),
    "el": ("el-GR", "Google.el-GR-Standard-A"),
    "uk": ("uk-UA", "Google.uk-UA-Standard-A"),
    "he": ("he-IL", "Google.he-IL-Standard-A"),
    "ka": ("ka-GE", "Google.ka-GE-Standard-A"),
    "sr": ("sr-RS", "Google.sr-RS-Standard-A"),
    "cs": ("cs-CZ", "Google.cs-CZ-Standard-A"),
    "ar": ("ar-AE", "Polly.Hala-Neural"),
}
MAX_MENU = 5

MENU_TEXT = {
    "es": "Para español, pulse {n}.", "en": "For English, press {n}.", "ru": "Для русского языка нажмите {n}.",
    "de": "Für Deutsch drücken Sie {n}.", "ca": "Per a català, premeu {n}.", "fr": "Pour le français, tapez {n}.",
    "it": "Per l'italiano, premere {n}.", "pt": "Para português, prima {n}.", "uk": "Для української натисніть {n}.",
    "el": "Για ελληνικά, πατήστε {n}.", "nl": "Voor Nederlands, druk {n}.", "pl": "Po polsku, naciśnij {n}.",
    "tr": "Türkçe için {n} tuşlayın.",
}

GREETING = {
    "es": "Hola, le atiende {bot}, la asistente virtual con inteligencia artificial de {name}. "
          "Puedo darle cita, cambiarla o anularla. ¿En qué puedo ayudarle?",
    "en": "Hello, this is {bot}, the AI virtual assistant of {name}. "
          "I can book, change or cancel an appointment. How can I help you?",
    "ru": "Здравствуйте, это {bot}, виртуальный ассистент {name} на основе искусственного интеллекта. "
          "Я могу записать вас, перенести или отменить запись. Чем могу помочь?",
    "de": "Hallo, hier ist {bot}, die KI-Assistentin von {name}. "
          "Ich kann Termine vereinbaren, verschieben oder absagen. Wie kann ich Ihnen helfen?",
    "ca": "Hola, us atén {bot}, l'assistent virtual amb intel·ligència artificial de {name}. "
          "Puc donar-vos cita, canviar-la o anul·lar-la. En què us puc ajudar?",
    "fr": "Bonjour, ici {bot}, l'assistante virtuelle à intelligence artificielle de {name}. "
          "Je peux prendre, modifier ou annuler un rendez-vous. Comment puis-je vous aider ?",
    "it": "Buongiorno, sono {bot}, l'assistente virtuale con intelligenza artificiale di {name}. "
          "Posso fissare, spostare o annullare un appuntamento. Come posso aiutarla?",
    "pt": "Olá, fala {bot}, a assistente virtual com inteligência artificial de {name}. "
          "Posso marcar, alterar ou cancelar uma consulta. Como posso ajudar?",
    "uk": "Добрий день, це {bot}, віртуальний асистент {name} на основі штучного інтелекту. "
          "Я можу записати вас, перенести або скасувати запис. Чим можу допомогти?",
}

WAIT_TEXT = {"es": "Un momento, por favor.", "en": "One moment, please.", "ru": "Одну секунду.",
             "de": "Einen Moment, bitte.", "ca": "Un moment, si us plau.", "fr": "Un instant, s'il vous plaît.",
             "it": "Un momento, prego.", "pt": "Um momento, por favor.", "uk": "Одну секунду."}
NO_INPUT_TEXT = {"es": "¿Sigue ahí? No le he oído.", "en": "Are you still there? I didn't hear you.",
                 "ru": "Вы меня слышите? Я ничего не расслышала.", "de": "Sind Sie noch da? Ich habe Sie nicht gehört.",
                 "ca": "Encara hi sou? No us he sentit.", "fr": "Vous êtes toujours là ? Je ne vous ai pas entendu.",
                 "it": "È ancora in linea? Non l'ho sentita.", "pt": "Ainda está aí? Não o ouvi.",
                 "uk": "Ви мене чуєте? Я нічого не почула."}
BYE_TEXT = {"es": "Gracias por llamar. Hasta pronto.", "en": "Thank you for calling. Goodbye.",
            "ru": "Спасибо за звонок. До свидания.", "de": "Danke für Ihren Anruf. Auf Wiederhören.",
            "ca": "Gràcies per trucar. Fins aviat.", "fr": "Merci de votre appel. Au revoir.",
            "it": "Grazie per la chiamata. Arrivederci.", "pt": "Obrigado pela chamada. Até breve.",
            "uk": "Дякуємо за дзвінок. До побачення."}
UNAVAILABLE_TEXT = {"es": "Lo sentimos, este servicio no está disponible ahora. Llame más tarde, por favor.",
                    "en": "Sorry, this service is not available right now. Please call again later.",
                    "ru": "Извините, сейчас сервис недоступен. Пожалуйста, перезвоните позже."}


def _txt(table: dict, lang: str) -> str:
    return table.get(lang) or table["en"]


def available_languages(business: Business) -> list[str]:
    langs = [lang for lang in business.languages if lang in VOICES][:MAX_MENU]
    return langs or ["en"]


def greeting_for(business: Business, lang: str) -> str:
    return _txt(GREETING, lang).format(bot=business.bot_name, name=business.name)


def _say(text: str, lang: str) -> str:
    _, voice = VOICES.get(lang, VOICES["en"])
    return f'<Say voice="{voice}">{escape(text)}</Say>'


def twiml(*parts: str) -> str:
    return '<?xml version="1.0" encoding="UTF-8"?><Response>' + "".join(parts) + "</Response>"


def menu_twiml(business: Business) -> str:
    langs = available_languages(business)
    if len(langs) == 1:
        return twiml(f'<Redirect method="POST">/voice/lang?lang={langs[0]}</Redirect>')
    says = "".join(
        _say(MENU_TEXT.get(lang, "For {name}, press {n}.").format(n=i + 1, name=lang), lang if lang in MENU_TEXT else "en")
        for i, lang in enumerate(langs))
    return twiml(
        f'<Gather input="dtmf" numDigits="1" timeout="4" action="/voice/lang" method="POST">{says}</Gather>',
        f'<Redirect method="POST">/voice/lang?lang={langs[0]}</Redirect>',
    )


def lang_from_digit(business: Business, digit: str | None) -> str:
    """Цифра из меню → язык. Неизвестная цифра или её отсутствие → первый язык бизнеса."""
    langs = available_languages(business)
    if digit and digit.isdigit() and 1 <= int(digit) <= len(langs):
        return langs[int(digit) - 1]
    return langs[0]


def gather_twiml(text: str, lang: str, retries: int = 0) -> str:
    """Произносим текст и слушаем ответ (клиент может перебить бота)."""
    code, _ = VOICES.get(lang, VOICES["en"])
    return twiml(
        f'<Gather input="speech" language="{code}" speechTimeout="auto" timeout="6" '
        f'action="/voice/turn?lang={lang}&amp;retries={retries}" method="POST" actionOnEmptyResult="true">'
        f"{_say(text, lang)}</Gather>",
    )


def wait_twiml(lang: str, first: bool) -> str:
    parts = [_say(_txt(WAIT_TEXT, lang), lang)] if first else []
    parts += ['<Pause length="1"/>', f'<Redirect method="POST">/voice/poll?lang={lang}</Redirect>']
    return twiml(*parts)


def hangup_twiml(text: str | None, lang: str) -> str:
    return twiml(_say(text, lang) if text else "", "<Hangup/>")


def no_input_text(lang: str) -> str:
    return _txt(NO_INPUT_TEXT, lang)


def bye_text(lang: str) -> str:
    return _txt(BYE_TEXT, lang)


def unavailable_twiml(lang: str = "en") -> str:
    return hangup_twiml(_txt(UNAVAILABLE_TEXT, lang), lang)


def valid_twilio_signature(auth_token: str, url: str, params: dict[str, str], signature: str) -> bool:
    """Проверка заголовка X-Twilio-Signature (чтобы никто кроме Twilio не дёргал вебхук)."""
    payload = url + "".join(k + params[k] for k in sorted(params))
    digest = hmac.new(auth_token.encode(), payload.encode(), hashlib.sha1).digest()
    return hmac.compare_digest(base64.b64encode(digest).decode(), signature or "")
