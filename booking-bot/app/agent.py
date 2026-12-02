"""Бот-администратор: цикл "модель → инструменты → модель" поверх Claude Messages API."""
from __future__ import annotations

import json
import logging
import threading
import time
from dataclasses import dataclass, field
from typing import Any, Callable

import anthropic

from .config import Clinic, Settings
from .prompts import TOOLS, build_session_context, build_system_prompt
from .store import BookingError, Store, normalize_phone

log = logging.getLogger("booking-bot")

MAX_TOOL_ROUNDS = 8

FALLBACK_TEXT = {
    "es": "Disculpe, ahora mismo no puedo completar la gestión. Le llamará nuestra recepción lo antes posible.",
    "en": "Sorry, I can't complete this right now. Our reception team will call you back as soon as possible.",
    "ru": "Извините, сейчас я не могу это оформить. Администратор клиники перезвонит вам как можно скорее.",
    "de": "Entschuldigung, das kann ich gerade nicht erledigen. Unsere Rezeption ruft Sie so bald wie möglich zurück.",
    "ca": "Disculpeu, ara mateix no ho puc gestionar. La recepció us trucarà tan aviat com sigui possible.",
}


@dataclass
class Session:
    id: str
    channel: str  # "voice" | "whatsapp" | "telegram" | "web"
    caller_phone: str | None = None  # номер, подтверждённый каналом (Caller ID / WhatsApp)
    language: str | None = None
    greeting: str | None = None  # приветствие, уже произнесённое системой (голосовой канал)
    messages: list[dict] = field(default_factory=list)
    ended: bool = False
    updated_at: float = field(default_factory=time.time)
    lock: threading.Lock = field(default_factory=threading.Lock, repr=False)


class SessionManager:
    """Переписка хранится только в памяти и удаляется через TTL (минимизация данных по GDPR)."""

    def __init__(self, ttl_minutes: int = 120):
        self.ttl = ttl_minutes * 60
        self._sessions: dict[str, Session] = {}
        self._lock = threading.Lock()

    def get(self, session_id: str, channel: str, caller_phone: str | None = None,
            language: str | None = None) -> Session:
        with self._lock:
            self._purge()
            s = self._sessions.get(session_id)
            if s is None or s.ended:
                s = Session(id=session_id, channel=channel,
                            caller_phone=normalize_phone(caller_phone) if caller_phone else None,
                            language=language)
                self._sessions[session_id] = s
            s.updated_at = time.time()
            return s

    def peek(self, session_id: str) -> Session | None:
        return self._sessions.get(session_id)

    def drop(self, session_id: str) -> None:
        with self._lock:
            self._sessions.pop(session_id, None)

    def _purge(self) -> None:
        cutoff = time.time() - self.ttl
        for sid in [sid for sid, s in self._sessions.items() if s.updated_at < cutoff]:
            del self._sessions[sid]


@dataclass
class Reply:
    text: str
    ended: bool = False
    events: list[dict] = field(default_factory=list)  # что бот сделал: записи, отмены, перезвоны


class BookingAgent:
    def __init__(self, clinic: Clinic, store: Store, settings: Settings,
                 client: Any | None = None, on_event: Callable[[Session, dict], None] | None = None):
        self.clinic = clinic
        self.store = store
        self.settings = settings
        self.client = client or anthropic.Anthropic()
        self.system_prompt = build_system_prompt(clinic)
        self.on_event = on_event

    # -------------------------------------------------------------- public
    def reply(self, session: Session, user_text: str) -> Reply:
        """Добавляет реплику пациента, гоняет цикл с инструментами и возвращает ответ бота."""
        with session.lock:
            return self._reply_locked(session, user_text)

    # ------------------------------------------------------------ internal
    def _reply_locked(self, session: Session, user_text: str) -> Reply:
        start_len = len(session.messages)
        content: list[dict] = []
        if not session.messages:
            content.append({"type": "text", "text": build_session_context(
                self.clinic, session.channel, self.store.now(), session.caller_phone, session.language,
                session.greeting)})
        content.append({"type": "text", "text": user_text.strip() or "(silencio)"})
        # История только дописывается (никогда не редактируется) — так её можно кэшировать.
        session.messages.append({"role": "user", "content": content})

        events: list[dict] = []
        texts: list[str] = []
        interim: list[str] = []
        ended = False
        for _ in range(MAX_TOOL_ROUNDS):
            try:
                response = self._call_model(session.messages)
            except anthropic.APIError as e:
                log.exception("Claude API error: %s", e)
                # Откатываем незавершённый ход целиком, чтобы история осталась корректной.
                del session.messages[start_len:]
                return Reply(self._fallback(session), ended=False, events=events)

            session.messages.append({"role": "assistant", "content": response.content})
            round_texts = [b.text for b in response.content if b.type == "text" and b.text.strip()]
            closing = any(b.type == "tool_use" and b.name == "end_conversation" for b in response.content)
            if response.stop_reason == "tool_use" and not closing:
                # Текст рядом с вызовом инструмента — это рассуждения модели («сначала спрошу про страховку»),
                # клиенту его не показываем. Запоминаем только как запасной вариант на случай пустого финала.
                interim = round_texts or interim
            else:
                texts.extend(round_texts)

            if response.stop_reason == "refusal":
                log.warning("Model refusal in session %s", session.id)
                return Reply(texts[-1] if texts else self._fallback(session), events=events)
            if response.stop_reason == "pause_turn":
                continue
            if response.stop_reason != "tool_use":
                break

            results = []
            for block in response.content:
                if block.type != "tool_use":
                    continue
                if block.name == "end_conversation" and not texts and session.channel != "voice":
                    # Молча закрывать нельзя: клиент должен получить ответ (подтверждение записи, прощание).
                    results.append({"type": "tool_result", "tool_use_id": block.id, "is_error": True, "content": (
                        "Not closed: the client has not received any reply in this turn. Write your reply to the "
                        "client now, in their language (confirm what was done, then say goodbye), and call "
                        "end_conversation in that same reply.")})
                    continue
                result, is_error, event = self._run_tool(session, block.name, block.input)
                if event:
                    events.append(event)
                    if self.on_event:
                        try:
                            self.on_event(session, event)
                        except Exception:  # уведомления не должны ломать диалог
                            log.exception("on_event failed")
                if block.name == "end_conversation":
                    ended = True
                results.append({"type": "tool_result", "tool_use_id": block.id,
                                "content": json.dumps(result, ensure_ascii=False), "is_error": is_error})
            # Все результаты инструментов — одним сообщением.
            session.messages.append({"role": "user", "content": results})
            if ended and texts:
                # Разговор закрыт и прощание уже сказано. Ещё один вызов модели дал бы только
                # служебный отчёт («записала, попрощалась»), который клиенту показывать нельзя.
                # Если прощания ещё нет — даём модели его написать.
                break
        else:
            log.warning("Too many tool rounds in session %s", session.id)

        if ended:
            session.ended = True
        text = "\n".join(texts or interim).strip() or self._fallback(session)
        return Reply(text, ended=ended, events=events)

    def _call_model(self, messages: list[dict]):
        return self.client.beta.messages.create(
            model=self.settings.model,
            max_tokens=16000,
            system=self.system_prompt,
            tools=TOOLS,
            messages=messages,
            output_config={"effort": self.settings.effort},
            cache_control={"type": "ephemeral"},
            # Если основная модель откажется отвечать, API сам повторит запрос на запасной модели.
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
        )

    def _fallback(self, session: Session) -> str:
        return FALLBACK_TEXT.get(session.language or "es", FALLBACK_TEXT["es"])

    def _run_tool(self, session: Session, name: str, args: dict) -> tuple[Any, bool, dict | None]:
        """Выполняет инструмент. Возвращает (результат, это_ошибка, событие_для_уведомлений)."""
        try:
            if name == "find_free_slots":
                slots = self.store.find_free_slots(
                    service_id=args["service_id"], date_from=args.get("date_from"), date_to=args.get("date_to"),
                    part_of_day=args.get("part_of_day") or "any", staff_id=args.get("staff_id"),
                    preferred_time=args.get("preferred_time"))
                if not slots:
                    return {"slots": [], "hint": "No free slots in that range. Try other dates or part of day."}, False, None
                return {"slots": [s.as_dict() for s in slots]}, False, None

            if name == "create_booking":
                booking = self.store.create_booking(
                    service_id=args["service_id"], start=args["start"], staff_id=args["staff_id"],
                    patient_name=args["patient_name"], patient_phone=args["patient_phone"],
                    insurance=args.get("insurance"), language=args.get("language") or session.language,
                    channel=session.channel, notes=args.get("notes"))
                return {"ok": True, "booking": booking}, False, {"type": "booking_created", "booking": booking}

            if name == "find_my_bookings":
                if session.caller_phone:
                    return {"bookings": self.store.find_bookings(session.caller_phone)}, False, None
                code = (args.get("booking_code") or "").strip()
                if not code:
                    return {"error": "Phone not verified on this channel: ask for the booking code too."}, True, None
                return {"bookings": self.store.find_bookings(args["patient_phone"], booking_code=code)}, False, None

            if name == "cancel_booking":
                phone = self._lookup_phone(session, args["patient_phone"])
                booking = self.store.cancel_booking(args["booking_id"], phone)
                return {"ok": True, "booking": booking}, False, {"type": "booking_cancelled", "booking": booking}

            if name == "request_callback":
                cb = self.store.create_callback(
                    patient_phone=args["patient_phone"], reason=args["reason"],
                    patient_name=args.get("patient_name"), urgent=bool(args.get("urgent")),
                    language=args.get("language") or session.language, channel=session.channel)
                return {"ok": True, "callback": cb}, False, {"type": "callback_requested", "callback": cb}

            if name == "end_conversation":
                return {"ok": True}, False, None

            return {"error": f"Unknown tool {name}"}, True, None
        except BookingError as e:
            return {"error": str(e)}, True, None
        except (KeyError, ValueError, TypeError) as e:
            return {"error": f"Invalid arguments: {e}"}, True, None

    @staticmethod
    def _lookup_phone(session: Session, requested: str) -> str:
        """Если номер подтверждён каналом (звонок, WhatsApp), смотреть и отменять можно только его записи."""
        return session.caller_phone or requested
