"""Тесты цикла агента и HTTP-слоя с поддельным клиентом Claude (без сети и без ключа)."""
from datetime import datetime
from types import SimpleNamespace as NS

import pytest
from fastapi.testclient import TestClient

from app.agent import BookingAgent, SessionManager
from app.config import Settings, load_clinic
from app.server import create_app
from app.store import Store


def text(t):
    return NS(type="text", text=t)


def tool(id_, name, input_):
    return NS(type="tool_use", id=id_, name=name, input=input_)


class FakeClient:
    """Отдаёт заранее заготовленные ответы и запоминает, что ему прислали."""

    def __init__(self, script):
        self.script = list(script)
        self.calls = []
        self.beta = NS(messages=NS(create=self._create))

    def _create(self, **kwargs):
        self.calls.append({**kwargs, "messages": list(kwargs["messages"])})  # снимок истории
        step = self.script.pop(0)
        content = step(kwargs) if callable(step) else step
        stop = "tool_use" if any(b.type == "tool_use" for b in content) else "end_turn"
        return NS(content=content, stop_reason=stop)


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


def test_http_chat_and_admin(clinic, store):
    client = FakeClient([[text("Hola, ¿en qué puedo ayudarle?")]])
    settings = Settings(admin_password="secret")
    app = create_app(settings=settings, clinic=clinic, store=store, client=client)
    http = TestClient(app)
    r = http.post("/api/chat", json={"session_id": "abc", "message": "hola"})
    assert r.status_code == 200 and r.json()["reply"].startswith("Hola")
    assert http.get("/admin").status_code == 401
    assert http.get("/admin", auth=("admin", "secret")).status_code == 200
    assert "Clínica" in http.get("/").text


def test_voice_flow(clinic, store):
    client = FakeClient([[text("¿Para qué tratamiento desea la cita?")]])
    app = create_app(settings=Settings(), clinic=clinic, store=store, client=client)
    http = TestClient(app)
    form = {"CallSid": "CA123", "From": "+34600112233"}
    assert "<Gather" in http.post("/voice/incoming", data=form).text
    r = http.post("/voice/lang", data={**form, "Digits": "3"})
    assert 'language="ru-RU"' in r.text and "искусственного интеллекта" in r.text
    r = http.post("/voice/turn?lang=ru", data={**form, "SpeechResult": "Хочу записаться"})
    assert "/voice/poll" in r.text
    for _ in range(50):
        r = http.post("/voice/poll?lang=ru", data=form)
        if "<Gather" in r.text:
            break
    assert "¿Para qué tratamiento" in r.text


def test_whatsapp_webhook(clinic, store, monkeypatch):
    sent = []

    async def fake_send(token, pid, to, body):
        sent.append((to, body))

    monkeypatch.setattr("app.channels.whatsapp.send_text", fake_send)
    client = FakeClient([[text("¡Hola! ¿Qué necesita?")]])
    app = create_app(settings=Settings(), clinic=clinic, store=store, client=client)
    http = TestClient(app)
    payload = {"entry": [{"changes": [{"value": {
        "contacts": [{"wa_id": "34600112233", "profile": {"name": "Laura"}}],
        "messages": [{"from": "34600112233", "id": "wamid.1", "type": "text", "text": {"body": "Hola"}}]}}]}]}
    assert http.post("/webhooks/whatsapp", json=payload).status_code == 200
    assert sent == [("34600112233", "¡Hola! ¿Qué necesita?")]


def test_voice_catalan_menu(clinic, store):
    app = create_app(settings=Settings(), clinic=clinic, store=store, client=FakeClient([]))
    http = TestClient(app)
    assert "Per a català, premeu 5." in http.post("/voice/incoming", data={"CallSid": "CA9"}).text
    r = http.post("/voice/lang", data={"CallSid": "CA9", "From": "+34600112233", "Digits": "5"})
    assert 'language="ca-ES"' in r.text and "intel·ligència artificial" in r.text
