"""Тесты цикла агента и HTTP-слоя с поддельным клиентом Claude (без сети и без ключа)."""
from datetime import datetime

import pytest

from app.agent import BookingAgent, SessionManager
from app.config import Settings, load_clinic
from app.store import Store
from conftest import FakeClient, text, tool


@pytest.fixture
def clinic():
    return load_clinic("data/clinic.example.json")


@pytest.fixture
def store(clinic):
    s = Store(clinic, ":memory:")
    fixed = datetime(2026, 11, 30, 8, 0, tzinfo=clinic.tz)
    s.now = lambda: fixed
    return s


def last_tool_results(kwargs):
    return kwargs["messages"][-1]["content"]


def test_full_booking_flow(clinic, store):
    captured = {}

    def offer(kwargs):
        import json
        res = json.loads(last_tool_results(kwargs)[0]["content"])
        captured["slot"] = res["slots"][0]
        return [text("Tengo el martes 1 de diciembre a las 9:30. ¿Le va bien?")]

    def book(kwargs):
        s = captured["slot"]
        return [tool("t2", "create_booking", {
            "service_id": "limpieza", "start": s["start"], "staff_id": s["staff_id"],
            "patient_name": "Laura Gómez", "patient_phone": "+34600112233", "insurance": "privado",
            "language": "es", "notes": "Limpieza anual"})]

    client = FakeClient([
        [tool("t1", "find_free_slots", {"service_id": "limpieza", "date_from": "2026-12-01", "date_to": "2026-12-01",
                                        "part_of_day": "morning", "staff_id": None})],
        offer,
        book,
        [text("¡Listo! Su cita está confirmada."), tool("t3", "end_conversation", {"reason": "completed"})],
        [text("Hasta pronto.")],
    ])
    events = []
    agent = BookingAgent(clinic, store, Settings(), client=client, on_event=lambda s, e: events.append(e))
    sessions = SessionManager()
    session = sessions.get("wa:34600112233", "whatsapp", caller_phone="34600112233")

    r1 = agent.reply(session, "Hola, quiero una limpieza el martes por la mañana")
    assert "martes" in r1.text and not r1.ended
    # контекст сессии (дата, канал, телефон) уходит только в первом сообщении
    first_user = client.calls[0]["messages"][0]["content"]
    assert "Session context" in first_user[0]["text"] and "+34600112233" in first_user[0]["text"]
    assert client.calls[0]["fallbacks"] == "default"
    assert client.calls[0]["output_config"] == {"effort": "low"}

    r2 = agent.reply(session, "Sí, perfecto. Laura Gómez")
    assert r2.ended and session.ended
    assert [e["type"] for e in events] == ["booking_created"]
    booking = events[0]["booking"]
    assert booking["patient_name"] == "Laura Gómez" and booking["channel"] == "whatsapp"
    # результаты инструментов приходят одним user-сообщением
    assert all(b["type"] == "tool_result" for b in client.calls[3]["messages"][-1]["content"])


def test_verified_phone_cannot_see_others_bookings(clinic, store):
    slot = store.find_free_slots("primera_visita", "2026-12-02", "2026-12-02")[0]
    store.create_booking("primera_visita", slot.start.isoformat(), slot.staff_id, "Víctima", "611111111")
    client = FakeClient([
        [tool("t1", "find_my_bookings", {"patient_phone": "611111111"})],  # пытается подсмотреть чужие
        lambda kw: [text(last_tool_results(kw)[0]["content"])],
    ])
    agent = BookingAgent(clinic, store, Settings(), client=client)
    session = SessionManager().get("call:CA1", "voice", caller_phone="+34622222222")
    r = agent.reply(session, "¿Qué citas tengo?")
    assert '"bookings": []' in r.text


def test_tool_error_is_reported_to_model(clinic, store):
    client = FakeClient([
        [tool("t1", "create_booking", {"service_id": "limpieza", "start": "2026-12-01T14:30", "staff_id": "higienista_ana",
                                       "patient_name": "X", "patient_phone": "600112233", "insurance": None,
                                       "language": "es", "notes": None})],
        lambda kw: [text("is_error=" + str(last_tool_results(kw)[0]["is_error"]))],
    ])
    agent = BookingAgent(clinic, store, Settings(), client=client)
    r = agent.reply(SessionManager().get("web:1", "web"), "Resérvame a las 14:30")
    assert r.text == "is_error=True"


def test_text_next_to_tool_call_is_not_shown(clinic, store):
    """Рассуждения модели рядом с вызовом инструмента («Ask insurance first») клиенту не показываются."""
    client = FakeClient([
        [text("Ask insurance first (one question at a time)."),
         tool("t1", "find_free_slots", {"service_id": "limpieza", "date_from": "2026-12-01",
                                        "date_to": "2026-12-01", "part_of_day": "morning", "staff_id": None})],
        [text("¿Viene por seguro o como paciente privado?")],
    ])
    agent = BookingAgent(clinic, store, Settings(), client=client)
    session = SessionManager().get("s-interim", "web")
    reply = agent.reply(session, "Quiero una limpieza mañana")
    assert reply.text == "¿Viene por seguro o como paciente privado?"
    assert "Ask insurance" not in reply.text


def test_no_text_after_end_conversation(clinic, store):
    """После прощания модель не вызывается снова: её служебный отчёт не должен попасть клиенту."""
    client = FakeClient([
        [text("¡Hasta pronto, Laura!"), tool("t1", "end_conversation", {"reason": "completed"})],
        [text("Laura's appointment is booked. I said goodbye and closed the conversation.")],
    ])
    agent = BookingAgent(clinic, store, Settings(), client=client)
    session = SessionManager().get("web:x", "web")
    r = agent.reply(session, "Nada más, gracias")
    assert r.ended and r.text == "¡Hasta pronto, Laura!"
    assert len(client.calls) == 1


def test_goodbye_after_silent_end_conversation(clinic, store):
    """Молча закрыть разговор нельзя: модель получает ошибку и сначала пишет клиенту ответ."""
    client = FakeClient([
        [tool("t1", "end_conversation", {"reason": "completed"})],
        [text("Su cita está confirmada. ¡Hasta pronto!"), tool("t2", "end_conversation", {"reason": "completed"})],
    ])
    agent = BookingAgent(clinic, store, Settings(), client=client)
    session = SessionManager().get("web:y", "web")
    r = agent.reply(session, "Nada más, gracias")
    assert r.ended and r.text == "Su cita está confirmada. ¡Hasta pronto!"
    rejected = client.calls[1]["messages"][-1]["content"][0]
    assert rejected["is_error"] and "Not closed" in rejected["content"]
    assert len(client.calls) == 2
