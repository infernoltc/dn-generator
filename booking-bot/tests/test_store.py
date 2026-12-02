from datetime import datetime

import pytest

from app.config import load_clinic
from app.store import BookingError, Store, normalize_phone

TZ = None


@pytest.fixture
def store():
    clinic = load_clinic("data/clinic.example.json")
    s = Store(clinic, ":memory:")
    fixed = datetime(2026, 11, 30, 8, 0, tzinfo=clinic.tz)  # понедельник, 08:00
    s.now = lambda: fixed
    return s


def test_normalize_phone():
    assert normalize_phone("600 11 22 33") == "+34600112233"
    assert normalize_phone("+34 600-11-22-33") == "+34600112233"
    assert normalize_phone("0044 7700 900123") == "+447700900123"
    assert normalize_phone("whatsapp:+34600112233") == "+34600112233"
    assert normalize_phone("34600112233") == "+34600112233"  # wa_id из WhatsApp


def test_slots_respect_hours_and_siesta(store):
    slots = store.find_free_slots("limpieza", "2026-11-30", "2026-11-30", limit=50)
    assert slots, "должны быть свободные окна в понедельник"
    for s in slots:
        assert s.start.hour * 60 + s.start.minute >= 9 * 60 + 30
        # 45 минут не пересекают сиесту 14:00-16:30
        assert not (s.start.hour == 13 and s.start.minute > 15)
        assert s.staff_id == "higienista_ana"


def test_min_notice(store):
    store.now = lambda: datetime(2026, 11, 30, 10, 0, tzinfo=store.clinic.tz)
    slots = store.find_free_slots("primera_visita", "2026-11-30", "2026-11-30", limit=50)
    assert all(s.start >= datetime(2026, 11, 30, 12, 0, tzinfo=store.clinic.tz) for s in slots)


def test_closed_days(store):
    # 2026-12-05/06 — выходные, 2026-12-08 — праздник
    for day in ("2026-12-05", "2026-12-06", "2026-12-08"):
        assert store.find_free_slots("primera_visita", day, day) == []


def test_part_of_day(store):
    slots = store.find_free_slots("primera_visita", "2026-12-01", "2026-12-01", part_of_day="afternoon")
    assert slots and all(s.start.hour >= 16 for s in slots)


def test_book_and_no_double_booking(store):
    slot = store.find_free_slots("limpieza", "2026-12-01", "2026-12-01")[0]
    b = store.create_booking("limpieza", slot.start.isoformat(), slot.staff_id, "Ana Pérez", "600112233",
                             insurance="Sanitas", language="es", channel="web")
    assert b["id"].startswith("C-") and b["patient_phone"] == "+34600112233"
    with pytest.raises(BookingError):
        store.create_booking("limpieza", slot.start.isoformat(), slot.staff_id, "Otro", "611223344")
    # занятое окно больше не предлагается
    starts = {s.start for s in store.find_free_slots("limpieza", "2026-12-01", "2026-12-01", limit=50)}
    assert slot.start not in starts


def test_reject_outside_hours(store):
    with pytest.raises(BookingError):
        store.create_booking("limpieza", "2026-12-01T14:30", "higienista_ana", "Ana", "600112233")
    with pytest.raises(BookingError):
        store.create_booking("limpieza", "2026-12-05T10:00", "higienista_ana", "Ana", "600112233")


def test_wrong_staff_for_service(store):
    with pytest.raises(BookingError):
        store.create_booking("limpieza", "2026-12-01T10:00", "dr_lopez", "Ana", "600112233")


def test_find_and_cancel_requires_same_phone(store):
    slot = store.find_free_slots("primera_visita", "2026-12-02", "2026-12-02")[0]
    b = store.create_booking("primera_visita", slot.start.isoformat(), slot.staff_id, "Iván", "+7 999 123 45 67")
    assert [x["id"] for x in store.find_bookings("+79991234567")] == [b["id"]]
    with pytest.raises(BookingError):
        store.cancel_booking(b["id"], "600112233")
    assert store.cancel_booking(b["id"], "+79991234567")["status"] == "cancelled"
    assert store.find_bookings("+79991234567") == []


def test_dst_safe_storage(store):
    # бронь в летнее время (+02:00) должна корректно блокировать слот
    store.now = lambda: datetime(2027, 3, 29, 8, 0, tzinfo=store.clinic.tz)
    store.clinic.booking_horizon_days = 60
    slot = store.find_free_slots("limpieza", "2027-04-05", "2027-04-05")[0]
    store.create_booking("limpieza", slot.start.isoformat(), slot.staff_id, "Ana", "600112233")
    assert slot.start not in {s.start for s in store.find_free_slots("limpieza", "2027-04-05", "2027-04-05", limit=50)}
    assert store.find_bookings("600112233")[0]["start"].endswith("+02:00")


def test_callbacks(store):
    cb = store.create_callback("600112233", "Quiere hablar con recepción", urgent=True)
    assert store.list_callbacks()[0]["id"] == cb["id"]
    store.close_callback(cb["id"])
    assert store.list_callbacks() == []


def test_preferred_time_returns_closest_slots(store):
    slots = store.find_free_slots("limpieza", "2026-12-01", "2026-12-01", preferred_time="18:00")
    assert len(slots) == 3
    assert all(abs(s.start.hour * 60 + s.start.minute - 18 * 60) <= 60 for s in slots)
    assert slots == sorted(slots, key=lambda s: s.start)


def test_slots_spread_over_the_day(store):
    slots = store.find_free_slots("limpieza", "2026-12-01", "2026-12-01")
    assert len(slots) == 3
    hours = [s.start.hour for s in slots]
    assert hours[-1] - hours[0] >= 4, f"окна должны быть разнесены по дню, а не подряд: {hours}"


def test_preferred_time_invalid(store):
    with pytest.raises(BookingError):
        store.find_free_slots("limpieza", "2026-12-01", "2026-12-01", preferred_time="evening")
