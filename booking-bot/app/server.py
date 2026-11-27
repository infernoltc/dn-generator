"""HTTP-сервер: веб-чат, админка клиники, вебхуки телефона (Twilio) и WhatsApp (Meta)."""
from __future__ import annotations

import asyncio
import base64
import html
import logging
import secrets
from concurrent.futures import Future, ThreadPoolExecutor
from pathlib import Path
from urllib.parse import parse_qsl

from fastapi import BackgroundTasks, FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse, RedirectResponse, Response
from pydantic import BaseModel

from .agent import BookingAgent, Reply, Session, SessionManager
from .channels import voice, whatsapp
from .config import Clinic, Settings, load_clinic, load_settings
from .store import Store

log = logging.getLogger("booking-bot")
STATIC = Path(__file__).parent / "static"


class ChatIn(BaseModel):
    session_id: str
    message: str
    language: str | None = None


def create_app(settings: Settings | None = None, clinic: Clinic | None = None,
               store: Store | None = None, client=None) -> FastAPI:
    settings = settings or load_settings()
    clinic = clinic or load_clinic()
    store = store or Store(clinic, settings.db_path)

    def on_event(session: Session, event: dict) -> None:
        # Здесь подключаются уведомления клинике (email, Telegram, Slack) и SMS/WhatsApp-подтверждение пациенту.
        log.info("event %s session=%s channel=%s", event["type"], session.id, session.channel)

    agent = BookingAgent(clinic, store, settings, client=client, on_event=on_event)
    sessions = SessionManager(int(settings.session_ttl_minutes))
    pool = ThreadPoolExecutor(max_workers=16)
    voice_jobs: dict[str, Future] = {}

    app = FastAPI(title="Booking bot", docs_url=None, redoc_url=None)
    app.state.store = store
    app.state.sessions = sessions
    app.state.agent = agent

    # ------------------------------------------------------------- basics
    @app.get("/health")
    def health():
        return {"ok": True, "clinic": clinic.id}

    @app.get("/", response_class=HTMLResponse)
    def chat_page():
        page = (STATIC / "chat.html").read_text(encoding="utf-8")
        return page.replace("{{CLINIC_NAME}}", html.escape(clinic.name)).replace(
            "{{BOT_NAME}}", html.escape(clinic.bot_name))

    @app.post("/api/chat")
    async def chat(body: ChatIn):
        if not body.message.strip():
            raise HTTPException(400, "empty message")
        session = sessions.get("web:" + body.session_id[:64], "web", language=body.language)
        if not session.messages:
            session.greeting = "Hola, soy el asistente virtual de la clínica. ¿En qué puedo ayudarle?"
        reply: Reply = await asyncio.to_thread(agent.reply, session, body.message[:2000])
        return {"reply": reply.text, "ended": reply.ended, "events": reply.events}

    # -------------------------------------------------------------- admin
    def check_admin(request: Request) -> None:
        if not settings.admin_password:
            raise HTTPException(503, "Set ADMIN_PASSWORD to enable the admin panel")
        auth = request.headers.get("authorization", "")
        ok = False
        if auth.startswith("Basic "):
            try:
                user, _, pwd = base64.b64decode(auth[6:]).decode().partition(":")
                ok = secrets.compare_digest(user, "admin") and secrets.compare_digest(pwd, settings.admin_password)
            except Exception:
                ok = False
        if not ok:
            raise HTTPException(401, "auth required", headers={"WWW-Authenticate": 'Basic realm="admin"'})

    @app.get("/admin", response_class=HTMLResponse)
    def admin(request: Request):
        check_admin(request)
        return render_admin(clinic, store)

    @app.post("/admin/callbacks/{cb_id}/done")
    def callback_done(cb_id: str, request: Request):
        check_admin(request)
        store.close_callback(cb_id)
        return RedirectResponse("/admin", status_code=303)

    @app.get("/api/admin/bookings")
    def admin_bookings(request: Request):
        check_admin(request)
        return {"bookings": store.list_bookings(), "callbacks": store.list_callbacks()}

    # -------------------------------------------------------------- voice
    async def twilio_params(request: Request) -> dict[str, str]:
        params = dict(parse_qsl((await request.body()).decode()))
        if settings.twilio_auth_token:
            base = settings.public_base_url.rstrip("/")
            url = (base + request.url.path + (("?" + request.url.query) if request.url.query else "")) if base \
                else str(request.url)
            if not voice.valid_twilio_signature(settings.twilio_auth_token, url, params,
                                                request.headers.get("x-twilio-signature", "")):
                raise HTTPException(403, "bad signature")
        return params

    def xml(body: str) -> Response:
        return Response(body, media_type="application/xml")

    @app.post("/voice/incoming")
    async def voice_incoming(request: Request):
        await twilio_params(request)
        return xml(voice.menu_twiml(clinic))

    @app.post("/voice/lang")
    async def voice_lang(request: Request):
        params = await twilio_params(request)
        lang = request.query_params.get("lang") or voice.lang_from_digit(clinic, params.get("Digits"))
        greeting = voice.greeting_for(clinic, lang)
        session = sessions.get("call:" + params.get("CallSid", "test"), "voice",
                               caller_phone=params.get("From"), language=lang)
        session.greeting = greeting
        return xml(voice.gather_twiml(greeting, lang))

    @app.post("/voice/turn")
    async def voice_turn(request: Request):
        params = await twilio_params(request)
        lang = request.query_params.get("lang", "es")
        call_id = "call:" + params.get("CallSid", "test")
        speech = (params.get("SpeechResult") or "").strip()
        if not speech:
            retries = int(request.query_params.get("retries", "0"))
            if retries >= 1:
                sessions.drop(call_id)
                return xml(voice.hangup_twiml(voice.bye_text(lang), lang))
            return xml(voice.gather_twiml(voice.no_input_text(lang), lang, retries=retries + 1))
        session = sessions.get(call_id, "voice", caller_phone=params.get("From"), language=lang)
        voice_jobs[call_id] = pool.submit(agent.reply, session, speech)
        return xml(voice.wait_twiml(lang, first=True))

    @app.post("/voice/poll")
    async def voice_poll(request: Request):
        params = await twilio_params(request)
        lang = request.query_params.get("lang", "es")
        call_id = "call:" + params.get("CallSid", "test")
        job = voice_jobs.get(call_id)
        if job is None:
            return xml(voice.gather_twiml(voice.no_input_text(lang), lang))
        if not job.done():
            return xml(voice.wait_twiml(lang, first=False))
        voice_jobs.pop(call_id, None)
        reply: Reply = job.result()
        if reply.ended:
            sessions.drop(call_id)
            return xml(voice.hangup_twiml(reply.text, lang))
        return xml(voice.gather_twiml(reply.text, lang))

    @app.post("/voice/status")
    async def voice_status(request: Request):
        """Twilio сообщает о завершении звонка — удаляем переписку из памяти."""
        params = await twilio_params(request)
        if params.get("CallStatus") in ("completed", "failed", "busy", "no-answer", "canceled"):
            sessions.drop("call:" + params.get("CallSid", ""))
        return PlainTextResponse("ok")

    # ----------------------------------------------------------- whatsapp
    @app.get("/webhooks/whatsapp")
    def wa_verify(request: Request):
        q = request.query_params
        if q.get("hub.mode") == "subscribe" and settings.whatsapp_verify_token and \
                secrets.compare_digest(q.get("hub.verify_token", ""), settings.whatsapp_verify_token):
            return PlainTextResponse(q.get("hub.challenge", ""))
        raise HTTPException(403, "verification failed")

    @app.post("/webhooks/whatsapp")
    async def wa_incoming(request: Request, background: BackgroundTasks):
        raw = await request.body()
        if settings.whatsapp_app_secret and not whatsapp.valid_signature(
                settings.whatsapp_app_secret, raw, request.headers.get("x-hub-signature-256")):
            raise HTTPException(403, "bad signature")
        try:
            payload = await request.json()
        except Exception:
            raise HTTPException(400, "bad json")
        for msg in whatsapp.extract_messages(payload):
            background.add_task(handle_wa_message, msg)
        # Meta ждёт быстрый 200, ответ пациенту уходит отдельным запросом.
        return JSONResponse({"ok": True})

    async def handle_wa_message(msg: dict) -> None:
        to = msg["from"]
        if not msg.get("text"):
            await whatsapp.send_text(settings.whatsapp_token, settings.whatsapp_phone_number_id, to,
                                     whatsapp.NON_TEXT_REPLY["es"])
            return
        session = sessions.get("wa:" + to, "whatsapp", caller_phone=to)
        reply: Reply = await asyncio.to_thread(agent.reply, session, msg["text"][:2000])
        await whatsapp.send_text(settings.whatsapp_token, settings.whatsapp_phone_number_id, to, reply.text)

    return app


def render_admin(clinic: Clinic, store: Store) -> str:
    e = html.escape
    rows = "".join(
        f"<tr class='{e(b['status'])}'><td>{e(b['start'][:16].replace('T', ' '))}</td><td>{e(b['service_name'])}</td>"
        f"<td>{e(b['staff_name'])}</td><td>{e(b['patient_name'])}</td><td>{e(b['patient_phone'])}</td>"
        f"<td>{e(b['insurance'] or '')}</td><td>{e(b['language'] or '')}</td><td>{e(b['channel'] or '')}</td>"
        f"<td>{e(b['notes'] or '')}</td><td>{e(b['id'])}</td><td>{e(b['status'])}</td></tr>"
        for b in store.list_bookings()
    ) or "<tr><td colspan='11'>Sin citas</td></tr>"
    cbs = "".join(
        f"<tr><td>{'🔴' if c['urgent'] else ''}</td><td>{e(c['created_at'][:16].replace('T', ' '))}</td>"
        f"<td>{e(c['patient_name'] or '')}</td><td>{e(c['patient_phone'])}</td><td>{e(c['reason'])}</td>"
        f"<td>{e(c['language'] or '')}</td><td><form method='post' action='/admin/callbacks/{e(c['id'])}/done'>"
        f"<button>Hecho</button></form></td></tr>"
        for c in store.list_callbacks()
    ) or "<tr><td colspan='7'>Nada pendiente</td></tr>"
    return f"""<!doctype html><html lang="es"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Panel · {e(clinic.name)}</title>
<style>
body{{font-family:system-ui,sans-serif;margin:16px;color:#1d2433;background:#f6f7fb}}
h1{{font-size:20px}} h2{{font-size:16px;margin-top:28px}}
.wrap{{overflow-x:auto;background:#fff;border-radius:10px;box-shadow:0 1px 3px #0001}}
table{{border-collapse:collapse;width:100%;font-size:13px}} th,td{{padding:8px 10px;border-bottom:1px solid #eee;text-align:left;white-space:nowrap}}
th{{background:#f0f2f7}} tr.cancelled td{{color:#999;text-decoration:line-through}}
button{{padding:4px 10px;border-radius:6px;border:1px solid #ccd;background:#fff;cursor:pointer}}
</style></head><body>
<h1>{e(clinic.name)} — panel del asistente</h1>
<h2>Llamadas pendientes de devolver</h2>
<div class="wrap"><table><tr><th></th><th>Creado</th><th>Nombre</th><th>Teléfono</th><th>Motivo</th><th>Idioma</th><th></th></tr>{cbs}</table></div>
<h2>Próximas citas</h2>
<div class="wrap"><table><tr><th>Fecha</th><th>Servicio</th><th>Profesional</th><th>Paciente</th><th>Teléfono</th>
<th>Seguro</th><th>Idioma</th><th>Canal</th><th>Motivo</th><th>Código</th><th>Estado</th></tr>{rows}</table></div>
</body></html>"""


def build_default_app() -> FastAPI:
    try:
        from dotenv import load_dotenv
        load_dotenv(Path(__file__).resolve().parent.parent / ".env")
    except ImportError:
        pass
    logging.basicConfig(level=logging.INFO)
    return create_app()
