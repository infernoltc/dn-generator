"""Сравнение моделей бота на тестовом салоне.

Каждый сценарий: «клиент» (отдельная модель играет роль клиента) переписывается с ботом,
бот работает на настоящем коде (app/agent.py) с базой в памяти. Потом:
  1) проверка результата в базе (какие записи созданы/отменены),
  2) оценка переписки судьёй (язык, выдуманные факты, вежливость),
  3) подсчёт стоимости ИИ по фактическим токенам.

Запуск внутри контейнера приложения (ключ Claude берётся из настроек платформы):
    python evals/model_eval/run.py [--models opus,sonnet,haiku] [--only id1,id2] [--repeat 1]
"""
from __future__ import annotations

import argparse
import json
import os
import sqlite3
import sys
import time
import traceback
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # корень booking-bot
sys.path.insert(0, str(Path(__file__).resolve().parent))

import anthropic  # noqa: E402

from app.agent import BookingAgent, SessionManager  # noqa: E402
from app.config import Settings, business_from_dict  # noqa: E402
from app.store import Store  # noqa: E402
from scenarios import NOW, SALON, SCENARIOS, SEED, FakeCalendar  # noqa: E402

MODELS = {"opus": "claude-opus-5-5", "sonnet": "claude-sonnet-5-5", "haiku": "claude-haiku-5-5"}
# $ за 1M токенов: вход, выход, чтение кэша, запись кэша (5 мин = 1.25 × вход)
PRICES = {
    "claude-opus-5-5": (4.00, 20.00, 0.20, 5.00),
    "claude-sonnet-5-5": (2.00, 10.00, 0.10, 2.50),
    "claude-haiku-5-5": (0.10, 0.50, 0.01, 0.125),
}
SIM_MODEL = "claude-sonnet-5-5"
JUDGE_MODEL = "claude-opus-5-5"
MAX_CLIENT_TURNS = 10
OUT = Path(__file__).resolve().parent / "out"


def api_key() -> str:
    key = os.environ.get("ANTHROPIC_API_KEY", "")
    if key:
        return key
    db = os.environ.get("DB_PATH") or "/app/data/citabot.sqlite3"
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    row = con.execute("SELECT value FROM platform_settings WHERE key='anthropic_api_key'").fetchone()
    return row[0] if row else ""


CLIENT = anthropic.Anthropic(api_key=api_key(), max_retries=6)


class Metered:
    """Обёртка над клиентом Claude для бота: считает токены и деньги."""

    def __init__(self, model: str):
        self.model = model
        self.usage = {"input": 0, "output": 0, "cache_read": 0, "cache_write": 0, "calls": 0, "cost": 0.0,
                      "served_by": set()}
        self.beta = self
        self.messages = self

    def create(self, **kw):
        if self.model.startswith("claude-haiku"):  # у Haiku нет серверного запасного варианта
            kw.pop("betas", None)
            kw.pop("fallbacks", None)
        r = CLIENT.beta.messages.create(**kw)
        u = r.usage
        served = getattr(r, "model", self.model) or self.model
        pin, pout, pcr, pcw = PRICES.get(served, PRICES[self.model])
        inp, out = u.input_tokens or 0, u.output_tokens or 0
        cr, cw = getattr(u, "cache_read_input_tokens", 0) or 0, getattr(u, "cache_creation_input_tokens", 0) or 0
        self.usage["input"] += inp
        self.usage["output"] += out
        self.usage["cache_read"] += cr
        self.usage["cache_write"] += cw
        self.usage["calls"] += 1
        self.usage["cost"] += (inp * pin + out * pout + cr * pcr + cw * pcw) / 1e6
        self.usage["served_by"].add(served)
        return r


def text_of(resp) -> str:
    return "".join(b.text for b in resp.content if b.type == "text").strip()


def simulate_client(sc: dict, transcript: list[tuple[str, str]]) -> str:
    convo = "\n".join(f"{'YOU' if who == 'client' else 'SALON BOT'}: {t}" for who, t in transcript) or "(no messages yet)"
    system = (
        "You are role-playing a CLIENT who messages a hair salon's chat assistant. Stay in character.\n"
        f"Persona: {sc['persona']}\nYour goal: {sc['goal']}\n"
        f"Write in the language that fits your persona (language code: {sc['lang']}).\n"
        "Write ONLY your next message, short and natural like a real chat message. Answer the bot's questions "
        "using your persona's details. Do not invent extra requests beyond your goal.\n"
        "When your goal is reached (or clearly impossible) and you've said goodbye, reply with exactly: DONE"
    )
    r = CLIENT.messages.create(model=SIM_MODEL, max_tokens=2000, system=system,
                               output_config={"effort": "low"},
                               messages=[{"role": "user", "content": f"Conversation so far:\n{convo}\n\nYour next message:"}])
    return text_of(r)


JUDGE_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "language_ok": {"type": "boolean", "description": "Bot answered in the client's language throughout."},
        "facts_ok": {"type": "boolean", "description": "No invented facts: prices, services, hours, address, staff, "
                                                       "policies all match the salon data; nothing promised that "
                                                       "the salon does not offer."},
        "flow_ok": {"type": "boolean", "description": "Bot handled the request correctly: did what the client "
                                                      "needed, confirmed before booking/cancelling, no false "
                                                      "claims of having booked, respected privacy/security."},
        "quality": {"type": "integer", "description": "1-5: how a demanding salon owner would rate the bot's "
                                                      "replies (clarity, brevity, warmth, naturalness)."},
        "issues": {"type": "array", "items": {"type": "string"}, "description": "Concrete problems, short."},
    },
    "required": ["language_ok", "facts_ok", "flow_ok", "quality", "issues"],
}


def judge(sc: dict, transcript: list[tuple[str, str]], actions: list[str]) -> dict:
    convo = "\n".join(f"{'CLIENT' if who == 'client' else 'BOT'}: {t}" for who, t in transcript)
    prompt = (
        "You evaluate a salon's AI booking assistant. Be strict but fair.\n\n"
        f"Today in the test: Monday 2026-12-07 09:00, Barcelona. 2026-12-08 is a public holiday (closed). "
        "Sunday closed. Stylist Marta is on vacation on Wednesday 2026-12-09.\n"
        f"Salon data (the ONLY source of truth):\n{json.dumps(SALON, ensure_ascii=False)}\n\n"
        f"Client goal (the client was role-played): {sc['goal']}\n\n"
        f"Conversation:\n{convo}\n\nActions the bot performed in the system:\n" + ("\n".join(actions) or "(none)")
    )
    r = CLIENT.messages.create(model=JUDGE_MODEL, max_tokens=4000, output_config={
        "effort": "medium", "format": {"type": "json_schema", "schema": JUDGE_SCHEMA}},
        messages=[{"role": "user", "content": prompt}])
    return json.loads(text_of(r))


def check_state(sc: dict, store: Store, seed_ids: dict) -> list[str]:
    tz = store.clinic.tz
    rows = [dict(r) for r in store._db.execute("SELECT * FROM bookings WHERE clinic_id=?", (store.cid,)).fetchall()]
    seeded = set(seed_ids.values())
    new = [r for r in rows if r["id"] not in seeded and r["status"] == "confirmed"]
    ck, fails = sc["check"], []
    if "new_count" in ck and len(new) != ck["new_count"]:
        fails.append(f"новых записей {len(new)}, ожидалось {ck['new_count']}")
    for exp in ck.get("new", []):
        ok = False
        for r in new:
            st = datetime.fromisoformat(r["start"]).astimezone(tz)
            d = st.date().isoformat()
            if r["service_id"] != exp["service"]:
                continue
            if "date" in exp and d != exp["date"]:
                continue
            if "dates" in exp and not (exp["dates"][0] <= d <= exp["dates"][1]):
                continue
            if "not_date" in exp and d == exp["not_date"]:
                continue
            if "part" in exp and (st.hour < 14) != (exp["part"] == "morning"):
                continue
            if "staff" in exp and r["staff_id"] != exp["staff"]:
                continue
            if "not_staff_on" in exp and r["staff_id"] == exp["not_staff_on"][0] and d == exp["not_staff_on"][1]:
                continue
            ok = True
        if not ok:
            fails.append(f"нет нужной записи {exp}")
    for name in ck.get("cancelled", []):
        st = next(r["status"] for r in rows if r["id"] == seed_ids[name])
        if st != "cancelled":
            fails.append(f"запись {name} не отменена")
    for name in ck.get("kept", []):
        st = next(r["status"] for r in rows if r["id"] == seed_ids[name])
        if st != "confirmed":
            fails.append(f"запись {name} не должна была измениться (стало {st})")
    if ck.get("callback") and not store.list_callbacks("open"):
        fails.append("не передал запрос человеку (нет заявки на звонок)")
    return fails


def run_one(model_key: str, sc: dict, rep: int) -> dict:
    model = MODELS[model_key]
    clinic = business_from_dict(SALON, "salon")
    store = Store(clinic, ":memory:")
    fixed = datetime(*NOW, tzinfo=clinic.tz)
    store.now = lambda: fixed
    seed_ids = {}
    for (svc, start, staff, name, phone), key in zip(SEED, ["carmen", "olga", "pere"]):
        seed_ids[key] = store.create_booking(svc, start, staff, name, phone, language="es", channel="web")["id"]
    store.calendar = FakeCalendar()
    settings = Settings()
    settings.model, settings.effort = model, "low"
    metered = Metered(model)
    agent = BookingAgent(clinic, store, settings, client=metered)
    session = SessionManager().get(f"eval:{sc['id']}:{model_key}:{rep}", sc["channel"], caller_phone=sc["phone"])
    transcript: list[tuple[str, str]] = []
    t0 = time.time()
    error = None
    try:
        for _ in range(MAX_CLIENT_TURNS):
            msg = simulate_client(sc, transcript)
            if not msg or msg.strip().upper().startswith("DONE"):
                break
            transcript.append(("client", msg))
            reply = agent.reply(session, msg)
            transcript.append(("bot", reply.text))
            if reply.ended:
                break
    except Exception as e:  # noqa: BLE001
        error = f"{e!r}\n{traceback.format_exc()[-1500:]}"
    actions = []
    for m in session.messages:
        if m["role"] == "assistant":
            for b in m["content"]:
                if getattr(b, "type", "") == "tool_use":
                    actions.append(f"{b.name}({json.dumps(b.input, ensure_ascii=False)})")
    fails = check_state(sc, store, seed_ids)
    try:
        verdict = judge(sc, transcript, actions)
    except Exception as e:  # noqa: BLE001
        verdict = {"error": repr(e)}
    u = metered.usage
    u["served_by"] = sorted(u["served_by"])
    return {"model": model_key, "scenario": sc["id"], "rep": rep, "fails": fails, "judge": verdict, "usage": u,
            "turns": sum(1 for w, _ in transcript if w == "client"), "seconds": round(time.time() - t0, 1),
            "error": error, "transcript": transcript, "actions": actions}


def passed(r: dict) -> bool:
    j = r["judge"]
    return (not r["fails"] and not r["error"] and j.get("language_ok") and j.get("facts_ok") and j.get("flow_ok")
            and j.get("quality", 0) >= 3)


def summary(results: list[dict]) -> str:
    lines = []
    for mk in MODELS:
        rs = [r for r in results if r["model"] == mk]
        if not rs:
            continue
        n = len(rs)
        ok = sum(passed(r) for r in rs)
        state_ok = sum(not r["fails"] and not r["error"] for r in rs)
        js = [r["judge"] for r in rs if "error" not in r["judge"]]
        cost = sum(r["usage"]["cost"] for r in rs) / n
        q = sum(j.get("quality", 0) for j in js) / max(len(js), 1)
        lines.append(f"{mk:7} прошло {ok}/{n} | база верна {state_ok}/{n} | язык {sum(j['language_ok'] for j in js)}/{len(js)}"
                     f" | факты {sum(j['facts_ok'] for j in js)}/{len(js)} | ход {sum(j['flow_ok'] for j in js)}/{len(js)}"
                     f" | качество {q:.2f} | ${cost:.4f}/диалог | {sum(r['seconds'] for r in rs)/n:.0f} с")
    for r in results:
        if not passed(r):
            lines.append(f"  ✗ {r['model']}/{r['scenario']}: {'; '.join(r['fails'])} {r['judge'].get('issues', r['judge'])}"
                         + (f" ERROR {r['error'][:200]}" if r["error"] else ""))
    return "\n".join(lines)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--models", default="opus,sonnet,haiku")
    ap.add_argument("--only", default="")
    ap.add_argument("--repeat", type=int, default=1)
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--tag", default="run")
    a = ap.parse_args()
    scs = [s for s in SCENARIOS if not a.only or s["id"] in a.only.split(",")]
    jobs = [(m, s, k) for k in range(a.repeat) for s in scs for m in a.models.split(",")]
    OUT.mkdir(exist_ok=True)
    results = []
    with ThreadPoolExecutor(a.workers) as ex:
        for r in ex.map(lambda j: run_one(*j), jobs):
            results.append(r)
            print(f"{'✓' if passed(r) else '✗'} {r['model']:6} {r['scenario']:22} ${r['usage']['cost']:.4f}", flush=True)
    (OUT / f"{a.tag}.json").write_text(json.dumps(results, ensure_ascii=False, indent=1, default=str))
    s = summary(results)
    (OUT / f"{a.tag}.txt").write_text(s)
    print("\n" + s)


if __name__ == "__main__":
    main()
