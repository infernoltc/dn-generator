"""Google Календарь бизнеса: вход через Google (OAuth), занятость и запись событий.

Как работает:
- владелец нажимает «Подключить Google Календарь» и разрешает доступ к своему календарю;
- события в этом календаре делают время занятым: если в названии события есть имя сотрудника —
  только у него, иначе у всех (например, «Закрыто», «Отпуск»);
- каждая запись через бота появляется в календаре событием, отмена — удаляет его.
Ошибки Google никогда не ломают запись: бот пишет в свою базу, календарь — по возможности.
"""
from __future__ import annotations

import logging
import threading
import time
from datetime import datetime, timedelta
from urllib.parse import urlencode

import httpx

log = logging.getLogger("booking-bot.gcal")

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
API = "https://www.googleapis.com/calendar/v3"
SCOPES = "openid email https://www.googleapis.com/auth/calendar.events"
TAG = "citafox"  # метка в событиях, созданных CitaFox: их не считаем «чужой» занятостью (они уже в базе)


class GoogleError(Exception):
    pass


def auth_url(client_id: str, redirect_uri: str, state: str) -> str:
    return AUTH_URL + "?" + urlencode({
        "client_id": client_id, "redirect_uri": redirect_uri, "response_type": "code", "scope": SCOPES,
        "access_type": "offline", "prompt": "consent", "include_granted_scopes": "true", "state": state,
    })


def _post_token(data: dict) -> dict:
    r = httpx.post(TOKEN_URL, data=data, timeout=15)
    body = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
    if r.status_code != 200:
        raise GoogleError(body.get("error_description") or body.get("error") or f"HTTP {r.status_code}")
    return body


def exchange_code(client_id: str, client_secret: str, code: str, redirect_uri: str) -> tuple[str, str]:
    """Код из возврата Google → (refresh_token, email владельца календаря)."""
    tok = _post_token({"code": code, "client_id": client_id, "client_secret": client_secret,
                       "redirect_uri": redirect_uri, "grant_type": "authorization_code"})
    refresh = tok.get("refresh_token")
    if not refresh:
        raise GoogleError("Google did not return a refresh token")
    email = ""
    try:
        r = httpx.get("https://openidconnect.googleapis.com/v1/userinfo",
                      headers={"Authorization": f"Bearer {tok['access_token']}"}, timeout=10)
        email = r.json().get("email", "") if r.status_code == 200 else ""
    except httpx.HTTPError:
        pass
    return refresh, email


def revoke(token: str) -> None:
    try:
        httpx.post("https://oauth2.googleapis.com/revoke", data={"token": token}, timeout=10)
    except httpx.HTTPError:
        log.warning("Google revoke failed")


class GoogleCalendar:
    """Календарь одного бизнеса. Потокобезопасен; занятость кэшируется на минуту."""

    def __init__(self, client_id: str, client_secret: str, refresh_token: str, calendar_id: str = "primary",
                 staff_names: dict[str, str] | None = None, http: httpx.Client | None = None):
        self.client_id, self.client_secret, self.refresh_token = client_id, client_secret, refresh_token
        self.calendar_id = calendar_id or "primary"
        self.staff_names = staff_names or {}  # staff_id → имя
        self.http = http or httpx.Client(timeout=10)
        self._token: tuple[str, float] | None = None
        self._cache: dict[str, tuple[float, list]] = {}
        self._lock = threading.Lock()

    # ---------------------------------------------------------------- auth
    def _access_token(self) -> str:
        if self._token and self._token[1] > time.time() + 60:
            return self._token[0]
        tok = _post_token({"client_id": self.client_id, "client_secret": self.client_secret,
                           "refresh_token": self.refresh_token, "grant_type": "refresh_token"})
        self._token = (tok["access_token"], time.time() + int(tok.get("expires_in", 3600)))
        return self._token[0]

    def _req(self, method: str, path: str, **kw) -> dict:
        r = self.http.request(method, f"{API}{path}", headers={"Authorization": f"Bearer {self._access_token()}"}, **kw)
        if r.status_code == 404 and method == "DELETE":
            return {}
        if r.status_code >= 400:
            raise GoogleError(f"HTTP {r.status_code}: {r.text[:200]}")
        return r.json() if r.content else {}

    # ---------------------------------------------------------------- busy
    def busy(self, start: datetime, end: datetime) -> list[tuple[datetime, datetime, str | None]]:
        """[(начало, конец, staff_id или None = занят весь бизнес)] из событий календаря."""
        key = f"{start.isoformat()}|{end.isoformat()}"
        with self._lock:
            hit = self._cache.get(key)
            if hit and hit[0] > time.time():
                return hit[1]
        items, page = [], None
        while True:
            params = {"timeMin": start.isoformat(), "timeMax": end.isoformat(), "singleEvents": "true",
                      "orderBy": "startTime", "maxResults": 250}
            if page:
                params["pageToken"] = page
            data = self._req("GET", f"/calendars/{self.calendar_id}/events", params=params)
            items += data.get("items", [])
            page = data.get("nextPageToken")
            if not page:
                break
        result = []
        for ev in items:
            if ev.get("status") == "cancelled" or ev.get("transparency") == "transparent":
                continue
            if ev.get("extendedProperties", {}).get("private", {}).get(TAG):
                continue
            s, e = ev.get("start", {}), ev.get("end", {})
            if "dateTime" in s:
                b_start, b_end = datetime.fromisoformat(s["dateTime"]), datetime.fromisoformat(e["dateTime"])
            elif "date" in s:  # событие на весь день («Отпуск», «Закрыто»)
                b_start = datetime.fromisoformat(s["date"]).replace(tzinfo=start.tzinfo)
                b_end = datetime.fromisoformat(e["date"]).replace(tzinfo=start.tzinfo)
            else:
                continue
            title = (ev.get("summary") or "").lower()
            who = [sid for sid, name in self.staff_names.items() if name and name.lower() in title]
            if who:
                result += [(b_start, b_end, sid) for sid in who]
            else:
                result.append((b_start, b_end, None))
        with self._lock:
            self._cache[key] = (time.time() + 60, result)
        return result

    def forget_cache(self) -> None:
        with self._lock:
            self._cache.clear()

    # -------------------------------------------------------------- events
    def add_event(self, booking: dict, service_name: str, staff_name: str, tz: str) -> str:
        body = {
            "summary": f"{service_name} · {booking['patient_name']} ({staff_name})",
            "description": f"CitaFox {booking['id']}\n{booking['patient_name']} · {booking['patient_phone']}"
                           + (f"\n{booking['notes']}" if booking.get("notes") else ""),
            "start": {"dateTime": datetime.fromisoformat(booking["start"]).isoformat(), "timeZone": tz},
            "end": {"dateTime": datetime.fromisoformat(booking["end"]).isoformat(), "timeZone": tz},
            "extendedProperties": {"private": {TAG: booking["id"]}},
        }
        ev = self._req("POST", f"/calendars/{self.calendar_id}/events", json=body)
        self.forget_cache()
        return ev.get("id", "")

    def delete_event(self, event_id: str) -> None:
        if event_id:
            self._req("DELETE", f"/calendars/{self.calendar_id}/events/{event_id}")
            self.forget_cache()
