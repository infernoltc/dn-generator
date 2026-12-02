"""Расписание клиники: поиск свободных окон, записи, отмены, заявки на перезвон.

Сейчас данные лежат в SQLite. Для реальной клиники этот класс заменяется
адаптером к её программе (Gesden, Clinic Cloud, Google Calendar...): агенту
нужны только методы find_free_slots / create_booking / find_bookings /
cancel_booking / create_callback.
"""
from __future__ import annotations

import logging

import secrets
import sqlite3
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone

UTC = timezone.utc
from pathlib import Path

from .config import WEEKDAYS, Clinic
from .db import Database


class BookingError(Exception):
    """Ошибка, которую можно показать модели (и через неё пациенту)."""


@dataclass
class Slot:
    start: datetime
    end: datetime
    staff_id: str
    staff_name: str

    def as_dict(self) -> dict:
        return {
            "start": self.start.isoformat(timespec="minutes"),
            "end": self.end.isoformat(timespec="minutes"),
            "weekday": WEEKDAYS[self.start.weekday()],
            "staff_id": self.staff_id,
            "staff_name": self.staff_name,
        }




def normalize_phone(phone: str) -> str:
    """'+34 600 11 22 33' / '600112233' / 'whatsapp:+34600...' -> '+34600112233'."""
    phone = phone.replace("whatsapp:", "")
    digits = "".join(ch for ch in phone if ch.isdigit())
    if phone.strip().startswith("+"):
        return "+" + digits
    if digits.startswith("00"):
        return "+" + digits[2:]
    if len(digits) == 9 and digits[0] in "6789":  # испанский номер без кода страны
        return "+34" + digits
    return "+" + digits if digits else ""


log = logging.getLogger("booking-bot.store")


class Store:
    def __init__(self, clinic: Clinic, db: Database | str | Path = ":memory:"):
        """Расписание одного бизнеса. Все запросы ограничены его id (clinic.id)."""
        self.clinic = clinic
        self.db = db if isinstance(db, Database) else Database(db)
        self._db = self.db.conn
        self._lock = self.db.lock
        self.cid = clinic.id
        self.calendar = None  # GoogleCalendar бизнеса, если подключён (app/gcal.py)

    # ------------------------------------------------------------------ time
    def now(self) -> datetime:
        return datetime.now(self.clinic.tz)

    def _parse_dt(self, value: str) -> datetime:
        try:
            dt = datetime.fromisoformat(value)
        except ValueError as e:
            raise BookingError(f"Fecha/hora no válida: {value!r}. Usa formato ISO, p.ej. 2026-12-03T10:30") from e
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=self.clinic.tz)
        return dt.astimezone(self.clinic.tz)

    # --------------------------------------------------------------- slots
    def _busy(self, staff_id: str, day: date) -> list[tuple[datetime, datetime]]:
        day_start = datetime.combine(day, datetime.min.time(), self.clinic.tz)
        day_end = day_start + timedelta(days=1)
        rows = self._db.execute(
            "SELECT start, end FROM bookings WHERE clinic_id=? AND staff_id=? AND status='confirmed'"
            " AND start < ? AND end > ?",
            (self.cid, staff_id, _utc(day_end), _utc(day_start)),
        ).fetchall()
        busy = [(datetime.fromisoformat(r["start"]), datetime.fromisoformat(r["end"])) for r in rows]
        if self.calendar is not None:
            try:  # занятость из Google Календаря: событие с именем сотрудника — только у него, иначе у всех
                busy += [(b0, b1) for b0, b1, who in self.calendar.busy(day_start, day_end) if who in (None, staff_id)]
            except Exception as e:  # noqa: BLE001 — Google недоступен: записываем по своей базе
                log.warning("Google Calendar busy failed for %s: %s", self.cid, e)
        return busy

    def _is_open_day(self, day: date) -> bool:
        return day.isoformat() not in self.clinic.closed_dates and bool(self.clinic.hours[WEEKDAYS[day.weekday()]])

    def find_free_slots(
        self,
        service_id: str,
        date_from: str | None = None,
        date_to: str | None = None,
        part_of_day: str = "any",
        staff_id: str | None = None,
        limit: int = 8,
        preferred_time: str | None = None,
    ) -> list[Slot]:
        """Свободные окна: до 3 в день. Если клиент назвал время (preferred_time «HH:MM») — ближайшие к нему,
        иначе — разнесённые по дню (начало, середина, конец), чтобы клиенту было из чего выбрать."""
        service = self.clinic.services.get(service_id)
        if not service:
            raise BookingError(f"Servicio desconocido: {service_id}. Servicios: {', '.join(self.clinic.services)}")
        staff = self.clinic.staff_for(service_id)
        if staff_id:
            staff = [s for s in staff if s.id == staff_id]
            if not staff:
                raise BookingError(f"{staff_id} no realiza el servicio {service_id}")

        now = self.now()
        earliest = now + timedelta(minutes=self.clinic.min_notice_minutes)
        horizon = (now + timedelta(days=self.clinic.booking_horizon_days)).date()
        d_from = date.fromisoformat(date_from) if date_from else now.date()
        d_to = date.fromisoformat(date_to) if date_to else min(d_from + timedelta(days=14), horizon)
        d_from = max(d_from, now.date())
        d_to = min(d_to, horizon)

        pref = None
        if preferred_time:
            try:
                hh, mm = str(preferred_time).strip().split(":")[:2]
                pref = int(hh) * 60 + int(mm)
            except ValueError as e:
                raise BookingError(f"preferred_time no válido: {preferred_time!r}. Usa HH:MM, p.ej. 18:00") from e
        step = timedelta(minutes=self.clinic.slot_step_minutes)
        duration = timedelta(minutes=service.duration_min)
        result: list[Slot] = []
        with self._lock:
            day = d_from
            while day <= d_to and len(result) < limit:
                if self._is_open_day(day):
                    day_slots: list[Slot] = []
                    for member in staff:
                        busy = self._busy(member.id, day)
                        for open_t, close_t in self.clinic.hours[WEEKDAYS[day.weekday()]]:
                            t = datetime.combine(day, open_t, self.clinic.tz)
                            close = datetime.combine(day, close_t, self.clinic.tz)
                            while t + duration <= close:
                                end = t + duration
                                if t >= earliest and _matches_part(t, part_of_day) and not any(
                                    t < b_end and end > b_start for b_start, b_end in busy
                                ):
                                    day_slots.append(Slot(t, end, member.id, member.name))
                                t += step
                    # не больше 3 вариантов в день, чтобы предложить разные дни
                    result += _pick_day(day_slots, pref, min(3, limit - len(result)))
                day += timedelta(days=1)
        return result

    # ------------------------------------------------------------ bookings
    def create_booking(
        self,
        service_id: str,
        start: str,
        staff_id: str,
        patient_name: str,
        patient_phone: str,
        insurance: str | None = None,
        language: str | None = None,
        channel: str | None = None,
        notes: str | None = None,
    ) -> dict:
        service = self.clinic.services.get(service_id)
        if not service:
            raise BookingError(f"Servicio desconocido: {service_id}")
        member = self.clinic.staff.get(staff_id)
        if not member or service_id not in member.services:
            raise BookingError(f"{staff_id} no realiza el servicio {service_id}")
        phone = normalize_phone(patient_phone)
        if len(phone) < 8:
            raise BookingError("Teléfono no válido; pide el número completo al paciente.")
        if not patient_name.strip():
            raise BookingError("Falta el nombre del paciente.")
        start_dt = self._parse_dt(start)
        end_dt = start_dt + timedelta(minutes=service.duration_min)
        if start_dt < self.now() + timedelta(minutes=self.clinic.min_notice_minutes):
            raise BookingError("Ese horario ya no está disponible (demasiado pronto). Busca otro hueco.")
        if not self._within_hours(start_dt, end_dt):
            raise BookingError("Ese horario está fuera del horario de la clínica. Busca huecos con find_free_slots.")

        with self._lock:
            for b_start, b_end in self._busy(staff_id, start_dt.date()):
                if start_dt < b_end and end_dt > b_start:
                    raise BookingError("Ese hueco acaba de ocuparse. Ofrece otros horarios con find_free_slots.")
            booking_id = "C-" + secrets.token_hex(3).upper()
            self._db.execute(
                "INSERT INTO bookings (id, clinic_id, service_id, staff_id, start, end, patient_name, patient_phone,"
                " insurance, language, channel, notes, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    booking_id, self.cid, service_id, staff_id, _utc(start_dt), _utc(end_dt),
                    patient_name.strip(), phone, insurance, language, channel, notes, _utc(self.now()),
                ),
            )
            self._db.commit()
        booking = self.get_booking(booking_id)
        self._calendar_add(booking)
        return booking

    # -------------------------------------------------------- Google Календарь
    def _calendar_add(self, booking: dict) -> None:
        if self.calendar is None:
            return
        try:
            event_id = self.calendar.add_event(booking, booking["service_name"], booking["staff_name"],
                                               self.clinic.timezone)
            with self._lock:
                self._db.execute("UPDATE bookings SET gcal_event_id=? WHERE clinic_id=? AND id=?",
                                 (event_id, self.cid, booking["id"]))
                self._db.commit()
        except Exception as e:  # noqa: BLE001 — запись уже сделана, календарь — по возможности
            log.warning("Google Calendar add failed for %s: %s", booking["id"], e)

    def _calendar_delete(self, booking_id: str) -> None:
        if self.calendar is None:
            return
        r = self._db.execute("SELECT gcal_event_id FROM bookings WHERE clinic_id=? AND id=?",
                             (self.cid, booking_id)).fetchone()
        if r and r["gcal_event_id"]:
            try:
                self.calendar.delete_event(r["gcal_event_id"])
            except Exception as e:  # noqa: BLE001
                log.warning("Google Calendar delete failed for %s: %s", booking_id, e)

    def _within_hours(self, start: datetime, end: datetime) -> bool:
        if not self._is_open_day(start.date()):
            return False
        for open_t, close_t in self.clinic.hours[WEEKDAYS[start.weekday()]]:
            if datetime.combine(start.date(), open_t, self.clinic.tz) <= start and end <= datetime.combine(
                start.date(), close_t, self.clinic.tz
            ):
                return True
        return False

    def _row_to_dict(self, r: sqlite3.Row) -> dict:
        d = dict(r)
        tz = self.clinic.tz
        d["start"] = datetime.fromisoformat(d["start"]).astimezone(tz).isoformat(timespec="minutes")
        d["end"] = datetime.fromisoformat(d["end"]).astimezone(tz).isoformat(timespec="minutes")
        service = self.clinic.services.get(d["service_id"])
        member = self.clinic.staff.get(d["staff_id"])
        d["service_name"] = service.title("es") if service else d["service_id"]
        d["staff_name"] = member.name if member else d["staff_id"]
        return d

    def get_booking(self, booking_id: str) -> dict:
        r = self._db.execute("SELECT * FROM bookings WHERE clinic_id=? AND id=?",
                             (self.cid, booking_id.strip().upper())).fetchone()
        if not r:
            raise BookingError(f"No existe la cita {booking_id}")
        return self._row_to_dict(r)

    def find_bookings(self, patient_phone: str, include_past: bool = False,
                      booking_code: str | None = None) -> list[dict]:
        phone = normalize_phone(patient_phone)
        q = "SELECT * FROM bookings WHERE clinic_id=? AND patient_phone=? AND status='confirmed'"
        args: list = [self.cid, phone]
        if booking_code:
            q += " AND id=?"
            args.append(booking_code.strip().upper())
        if not include_past:
            q += " AND start >= ?"
            args.append(_utc(self.now()))
        rows = self._db.execute(q + " ORDER BY start", args).fetchall()
        return [self._row_to_dict(r) for r in rows]

    def cancel_booking(self, booking_id: str, patient_phone: str) -> dict:
        booking = self.get_booking(booking_id)
        if booking["patient_phone"] != normalize_phone(patient_phone):
            raise BookingError("El teléfono no coincide con el de la cita. No se puede cancelar.")
        if booking["status"] != "confirmed":
            raise BookingError("La cita ya estaba cancelada.")
        with self._lock:
            self._db.execute("UPDATE bookings SET status='cancelled' WHERE clinic_id=? AND id=?",
                             (self.cid, booking["id"]))
            self._db.commit()
        self._calendar_delete(booking["id"])
        booking["status"] = "cancelled"
        return booking

    def list_bookings(self, date_from: str | None = None, limit: int = 200) -> list[dict]:
        day = date.fromisoformat(date_from) if date_from else self.now().date()
        since = _utc(datetime.combine(day, datetime.min.time(), self.clinic.tz))
        rows = self._db.execute(
            "SELECT * FROM bookings WHERE clinic_id=? AND start >= ? ORDER BY start LIMIT ?", (self.cid, since, limit)
        ).fetchall()
        return [self._row_to_dict(r) for r in rows]

    def owner_cancel(self, booking_id: str) -> None:
        """Отмена из кабинета владельца (без проверки телефона)."""
        with self._lock:
            self._db.execute("UPDATE bookings SET status='cancelled' WHERE clinic_id=? AND id=?",
                             (self.cid, booking_id))
            self._db.commit()
        self._calendar_delete(booking_id)

    def stats(self, days: int = 30) -> dict:
        since = _utc(self.now() - timedelta(days=days))
        r = self._db.execute(
            "SELECT COUNT(*) AS total, SUM(channel='voice') AS voice, SUM(channel='whatsapp') AS whatsapp,"
            " SUM(channel='telegram') AS telegram, SUM(channel='web') AS web,"
            " SUM(status='cancelled') AS cancelled FROM bookings WHERE clinic_id=? AND created_at >= ?",
            (self.cid, since),
        ).fetchone()
        return {k: (r[k] or 0) for k in r.keys()}

    # ----------------------------------------------------------- callbacks
    def create_callback(
        self,
        patient_phone: str,
        reason: str,
        patient_name: str | None = None,
        urgent: bool = False,
        language: str | None = None,
        channel: str | None = None,
    ) -> dict:
        phone = normalize_phone(patient_phone)
        if len(phone) < 8:
            raise BookingError("Teléfono no válido para devolver la llamada.")
        cb_id = "R-" + secrets.token_hex(3).upper()
        with self._lock:
            self._db.execute(
                "INSERT INTO callbacks (id, clinic_id, patient_name, patient_phone, reason, urgent, language, channel,"
                " created_at) VALUES (?,?,?,?,?,?,?,?,?)",
                (cb_id, self.cid, patient_name, phone, reason, int(urgent), language, channel, _utc(self.now())),
            )
            self._db.commit()
        return {"id": cb_id, "patient_phone": phone, "patient_name": patient_name, "reason": reason,
                "urgent": urgent, "status": "open"}

    def list_callbacks(self, status: str = "open") -> list[dict]:
        rows = self._db.execute(
            "SELECT * FROM callbacks WHERE clinic_id=? AND status=? ORDER BY urgent DESC, created_at", (self.cid, status)
        ).fetchall()
        return [dict(r) for r in rows]

    def close_callback(self, cb_id: str) -> None:
        with self._lock:
            self._db.execute("UPDATE callbacks SET status='done' WHERE clinic_id=? AND id=?", (self.cid, cb_id))
            self._db.commit()


def _utc(dt: datetime) -> str:
    """В базе время хранится в UTC: строки сравниваются корректно и при смене летнего/зимнего времени."""
    return dt.astimezone(UTC).isoformat()


def _pick_day(day_slots: list, pref: int | None, n: int) -> list:
    """До n окон одного дня с разным временем начала: ближайшие к pref (минуты от полуночи) или разнесённые по дню."""
    unique: dict[datetime, object] = {}
    for s in sorted(day_slots, key=lambda s: s.start):
        unique.setdefault(s.start, s)
    slots = list(unique.values())
    if n <= 0 or not slots:
        return []
    if pref is not None:
        chosen = sorted(slots, key=lambda s: (abs(s.start.hour * 60 + s.start.minute - pref), s.start))[:n]
    elif len(slots) <= n:
        chosen = slots
    else:
        idx = sorted({round(i * (len(slots) - 1) / (n - 1)) for i in range(n)}) if n > 1 else [0]
        chosen = [slots[i] for i in idx]
    return sorted(chosen, key=lambda s: s.start)


def _matches_part(t: datetime, part: str) -> bool:
    if part in (None, "", "any"):
        return True
    if part == "morning":
        return t.hour < 14
    if part == "afternoon":
        return t.hour >= 14
    return True
