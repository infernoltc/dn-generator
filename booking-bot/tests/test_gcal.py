"""Google Календарь: занятость, события при записи/отмене, вход через Google."""
from datetime import datetime

import httpx
import pytest

from app import gcal
from app.config import load_clinic
from app.store import Store
from test_platform import env, signup  # noqa: F401


class FakeCalendar:
    def __init__(self, busy=None, fail=False):
        self._busy, self.fail, self.added, self.deleted = busy or [], fail, [], []

    def busy(self, start, end):
        if self.fail:
            raise gcal.GoogleError("down")
        return [b for b in self._busy if b[0] < end and b[1] > start]

    def add_event(self, booking, service_name, staff_name, tz):
        if self.fail:
            raise gcal.GoogleError("down")
        self.added.append((booking["id"], service_name, staff_name))
        return "ev-" + booking["id"]

    def delete_event(self, event_id):
        self.deleted.append(event_id)


@pytest.fixture
def store():
    clinic = load_clinic("data/clinic.example.json")
    s = Store(clinic, ":memory:")
    s.now = lambda: datetime(2026, 11, 30, 8, 0, tzinfo=clinic.tz)
    return s


def at(store, h, m=0, day=1):
    return datetime(2026, 12, day, h, m, tzinfo=store.clinic.tz)


def test_whole_business_event_blocks_everyone(store):
    store.calendar = FakeCalendar([(at(store, 9), at(store, 13), None)])
    slots = store.find_free_slots("primera_visita", "2026-12-01", "2026-12-01", limit=50)
    assert slots and all(not (at(store, 9) <= s.start < at(store, 13)) for s in slots)


def test_staff_event_blocks_only_that_person(store):
    store.calendar = FakeCalendar([(at(store, 9), at(store, 21), "dra_garcia")])
    slots = store.find_free_slots("primera_visita", "2026-12-01", "2026-12-01", limit=50)
    assert slots and {s.staff_id for s in slots} == {"dr_lopez"}


def test_booking_creates_and_cancel_deletes_event(store):
    store.calendar = cal = FakeCalendar()
    slot = store.find_free_slots("limpieza", "2026-12-01", "2026-12-01")[0]
    b = store.create_booking("limpieza", slot.start.isoformat(), slot.staff_id, "Laura", "+34600112233")
    assert cal.added and cal.added[0][0] == b["id"] and cal.added[0][2] == "Ana Martín"
    store.cancel_booking(b["id"], "+34600112233")
    assert cal.deleted == ["ev-" + b["id"]]


def test_google_down_never_breaks_booking(store):
    store.calendar = FakeCalendar(fail=True)
    slot = store.find_free_slots("limpieza", "2026-12-01", "2026-12-01")[0]
    b = store.create_booking("limpieza", slot.start.isoformat(), slot.staff_id, "Laura", "+34600112233")
    assert b["status"] == "confirmed"


def test_calendar_parses_events(monkeypatch):
    tz = load_clinic("data/clinic.example.json").tz
    items = [
        {"summary": "Ana Martín — médico", "start": {"dateTime": "2026-12-01T10:00:00+01:00"}, "end": {"dateTime": "2026-12-01T11:00:00+01:00"}},
        {"summary": "Cerrado", "start": {"date": "2026-12-02"}, "end": {"date": "2026-12-03"}},
        {"summary": "Limpieza · Laura", "start": {"dateTime": "2026-12-01T12:00:00+01:00"}, "end": {"dateTime": "2026-12-01T12:45:00+01:00"},
         "extendedProperties": {"private": {"citafox": "C-1"}}},
        {"summary": "Libre", "transparency": "transparent", "start": {"dateTime": "2026-12-01T15:00:00+01:00"}, "end": {"dateTime": "2026-12-01T16:00:00+01:00"}},
    ]

    def handler(request):
        if request.url.host == "oauth2.googleapis.com":
            return httpx.Response(200, json={"access_token": "t", "expires_in": 3600})
        return httpx.Response(200, json={"items": items})

    http = httpx.Client(transport=httpx.MockTransport(handler))
    cal = gcal.GoogleCalendar("id", "secret", "refresh", staff_names={"higienista_ana": "Ana Martín"}, http=http)
    monkeypatch.setattr(gcal, "_post_token", lambda data: {"access_token": "t", "expires_in": 3600})  # без сети
    busy = cal.busy(datetime(2026, 12, 1, tzinfo=tz), datetime(2026, 12, 3, tzinfo=tz))
    assert [b[2] for b in busy] == ["higienista_ana", None]


def test_oauth_connect_callback_disconnect(monkeypatch):
    from fastapi.testclient import TestClient

    from app.config import Settings
    from app.db import Database
    from app.mailer import Mailer
    from app.server import create_app
    from conftest import FakeClient
    from test_platform import csrf_from

    settings = Settings(secret_key="test-secret", public_base_url="https://bot.example", insecure_cookies="1",
                        google_client_id="cid.apps.googleusercontent.com", google_client_secret="gsecret")
    app = create_app(settings=settings, db=Database(":memory:"), client=FakeClient(), mailer=Mailer(host=""))
    http, repo = TestClient(app, follow_redirects=False), app.state.repo
    signup(http)
    tenant = repo.by_slug("nails-by-ana")
    token = csrf_from(http, "/app/channels")
    r = http.post("/app/calendar/google/connect", data={"csrf": token})
    loc = r.headers["location"]
    assert loc.startswith(gcal.AUTH_URL) and "calendar.events" in loc and "access_type=offline" in loc
    assert "redirect_uri=https%3A%2F%2Fbot.example%2Foauth%2Fgoogle%2Fcallback" in loc
    state = httpx.URL(loc).params["state"]
    # чужое или поддельное состояние — отказ
    assert http.get("/oauth/google/callback?code=x&state=bad").headers["location"] == "/app/channels?error=gcal"
    monkeypatch.setattr(gcal, "exchange_code", lambda *a: ("refresh-1", "ana@gmail.com"))
    r = http.get(f"/oauth/google/callback?code=abc&state={state}")
    assert r.status_code == 303
    t = repo.get(tenant.id)
    assert t.gcal_refresh_token == "refresh-1" and t.gcal_email == "ana@gmail.com"
    assert app.state.runtime.get(t)[1].calendar is not None
    assert "ana@gmail.com" in http.get("/app/channels").text
    monkeypatch.setattr(gcal, "revoke", lambda token: None)
    http.post("/app/calendar/google/disconnect", data={"csrf": csrf_from(http, "/app/channels")})
    t = repo.get(tenant.id)
    assert t.gcal_refresh_token is None and app.state.runtime.get(t)[1].calendar is None


def test_channels_says_coming_soon_without_google_keys(env):  # noqa: F811
    signup(env["http"])
    page = env["http"].get("/app/channels?lang=en").text
    assert "Google Calendar" in page and "Coming soon" in page
