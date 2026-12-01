"""Файл кампаний для Google Ads Editor (Аккаунт → Импорт → Из файла).

    python marketing/google_ads.py --domain citafox.com          # → marketing/google-ads-import.csv

Всё импортируется на ПАУЗЕ: ничего не тратится, пока вы не проверите и не включите.
Географию и языки кампаний выставьте в Editor (указаны в столбце-подсказке ниже и в README).
"""
from __future__ import annotations

import argparse
import csv
from pathlib import Path

CAMPAIGNS = [
    {"name": "ES | Búsqueda | Negocios con citas", "budget": 15, "geo": "España", "lang": "Español",
     "negatives": ["trabajo", "empleo", "oferta de empleo", "ofertas", "sueldo", "salario", "curso", "cursos", "formación",
                   "prácticas", "plantilla", "descargar", "cv", "currículum", "convenio", "infojobs", "indeed", "que es",
                   "wikipedia", "gratis descargar"],
     "groups": [
         {"name": "Peluquerías y estética", "slug": "peluquerias",
          "kw": ["chatbot peluquería", "whatsapp citas peluquería", "programa citas peluquería", "reservas online peluquería",
                 "asistente virtual peluquería", "citas automáticas centro estética", "bot whatsapp salón de belleza"],
          "h": ["Bot de citas para salones", "Citas por WhatsApp 24/7", "Recepcionista IA 24/7", "Prueba gratis 14 días",
                "Sin tarjeta. Listo en 10 min", "Responde en cualquier idioma", "Aviso de cada cita al móvil",
                "Agenda llena sin contestar", "Para peluquerías y estética"],
          "d": ["Contesta a tus clientes por WhatsApp y web y reserva en tu agenda real. Pruébalo gratis.",
                "Responde en el idioma del cliente: español, inglés, ruso, alemán. 14 días gratis.",
                "Reserva, cambia y anula citas 24/7. Recibes el aviso de cada cita nueva en Telegram.",
                "Pegue el enlace de su web y el asistente rellena servicios y precios en un minuto."],
          "path": ["peluquerias", "citas"]},
         {"name": "Barberías", "slug": "barberias",
          "kw": ["app citas barbería", "reservas barbería whatsapp", "bot barbería", "programa citas barbería",
                 "citas online barbería"],
          "h": ["Bot de citas para barberías", "Tus clientes reservan solos", "Citas por WhatsApp 24/7", "Prueba gratis 14 días",
                "Sin tarjeta. Listo en 10 min", "Con su barbero de siempre", "Aviso de cada cita al móvil", "Recepcionista IA 24/7"],
          "d": ["Tus clientes reservan con su barbero por WhatsApp a cualquier hora. Pruébalo gratis.",
                "Contesta al momento mientras cortas. Reserva, cambia y anula citas 24/7.",
                "Responde en español, inglés, ruso o alemán. Recibes el aviso de cada cita en Telegram."],
          "path": ["barberias", "citas"]},
         {"name": "Clínicas dentales", "slug": "clinicas-dentales",
          "kw": ["recepcionista virtual clínica dental", "atención telefónica clínica dental", "whatsapp clínica dental citas",
                 "software citas dentista", "bot citas clínica dental"],
          "h": ["Recepcionista IA para clínicas", "Ningún paciente sin respuesta", "Citas 24/7 por WhatsApp", "Prueba gratis 14 días",
                "Atiende también llamadas", "Primera visita y urgencias", "Pacientes en su idioma", "Sin tarjeta. Listo en 10 min"],
          "d": ["Atiende WhatsApp, web y teléfono y da cita en su agenda. Lo clínico, siempre al dentista.",
                "Primera visita, limpieza o urgencia: reserva en su agenda y pregunta por la mutua.",
                "Responde en el idioma del paciente. 14 días gratis, sin tarjeta ni permanencia."],
          "path": ["clinicas", "dentales"]},
         {"name": "Fisioterapia y masaje", "slug": "fisioterapia",
          "kw": ["citas online fisioterapia", "programa citas fisioterapeuta", "whatsapp fisioterapia citas", "bot citas fisioterapia"],
          "h": ["Citas para fisioterapia 24/7", "Usted atiende, el bot contesta", "Recepcionista IA 24/7", "Prueba gratis 14 días",
                "Sin tarjeta. Listo en 10 min", "Primera visita y seguimiento"],
          "d": ["Durante la sesión no puede contestar: el asistente reserva por WhatsApp y web por usted.",
                "Distingue primera visita y seguimiento y reserva con su fisio. 14 días gratis."],
          "path": ["fisioterapia", "citas"]},
         {"name": "Talleres", "slug": "talleres",
          "kw": ["citas online taller mecánico", "programa citas taller", "whatsapp taller citas", "bot citas taller"],
          "h": ["Citas para talleres 24/7", "Su taller da citas solo", "Pide marca, modelo y año", "Prueba gratis 14 días",
                "Sin tarjeta. Listo en 10 min", "Recepcionista IA 24/7"],
          "d": ["Responde por WhatsApp y web, pide los datos del coche y reserva en su agenda.",
                "Diagnóstico, aceite, neumáticos: cada servicio con su duración. 14 días gratis."],
          "path": ["talleres", "citas"]},
     ]},
    {"name": "RU | Поиск | Бизнес за границей", "budget": 10,
     "geo": "Испания, Кипр, Португалия, Черногория, Сербия, Грузия, Израиль, Германия, ОАЭ", "lang": "Русский",
     "negatives": ["вакансия", "вакансии", "работа", "зарплата", "обучение", "курсы", "скачать", "бесплатно скачать",
                   "своими руками", "что такое", "резюме"],
     "groups": [
         {"name": "Мастера", "slug": "mastera",
          "kw": ["бот для записи клиентов", "онлайн запись для мастера маникюра", "бот записи whatsapp", "ии администратор для салона",
                 "запись клиентов через бота"],
          "h": ["ИИ-администратор 24/7", "Запись клиентов в WhatsApp", "Бот отвечает на любом языке", "14 дней бесплатно",
                "Для мастеров за границей", "Кабинет на русском языке", "Записи, пока вы спите", "Запуск за 10 минут"],
          "d": ["Бот отвечает клиентам на их языке и записывает в свободное время. 14 дней бесплатно.",
                "Бот говорит с клиентами на испанском, английском, греческом, а с вами — по-русски.",
                "Чат на сайте, Telegram и WhatsApp. Уведомление о каждой записи вам в Telegram. Без карты."],
          "path": ["mastera", "zapis"]},
         {"name": "Бизнес за границей", "slug": "biznes-za-granicej",
          "kw": ["чат бот для записи клиентов", "ии администратор", "автоматическая запись клиентов", "бот для бизнеса whatsapp"],
          "h": ["ИИ-администратор 24/7", "Для бизнеса за границей", "Бот отвечает на любом языке", "14 дней бесплатно",
                "Кабинет на русском языке", "Запуск за 10 минут"],
          "d": ["Бот отвечает клиентам на их языке и записывает в свободное время. 14 дней бесплатно.",
                "Салоны, клиники, репетиторы, автосервисы: 13 готовых шаблонов. Запуск за 10 минут."],
          "path": ["biznes", "zapis"]},
     ]},
    {"name": "US | Search | AI receptionist", "budget": 20, "geo": "United States", "lang": "English, Spanish",
     "negatives": ["job", "jobs", "hiring", "salary", "career", "course", "training", "free download", "template", "resume",
                   "indeed", "what is", "near me jobs"],
     "groups": [
         {"name": "Salons", "slug": "us-salons",
          "kw": ["ai receptionist for salons", "salon booking bot", "ai answering service salon", "nail salon appointment bot",
                 "virtual receptionist hair salon"],
          "h": ["AI Receptionist for Salons", "Never Miss a Booking Call", "Answers Calls 24/7", "Free 14-Day Trial",
                "No Credit Card Needed", "English and Spanish", "Live in 10 Minutes", "Instant Booking Alerts"],
          "d": ["Answers calls and messages 24/7, books into your calendar and alerts you instantly.",
                "Clients book while your hands are busy. English and Spanish. Free 14-day trial.",
                "Paste your website and services and prices fill in automatically. Live in 10 minutes."],
          "path": ["salons", "ai"]},
         {"name": "Dental", "slug": "us-dental",
          "kw": ["ai receptionist dental office", "dental answering service ai", "dental front desk ai", "virtual receptionist dental"],
          "h": ["AI Receptionist for Dentists", "Every New Patient Answered", "Answers Calls After 5 PM", "Free 14-Day Trial",
                "English and Spanish", "Books Exams and Cleanings"],
          "d": ["Answers calls and messages, books exams, cleanings and emergencies into your schedule.",
                "Never send new patients to voicemail. English and Spanish. Free 14-day trial."],
          "path": ["dental", "ai"]},
         {"name": "Bilingual", "slug": "us-bilingual",
          "kw": ["bilingual receptionist", "spanish speaking answering service", "bilingual ai receptionist",
                 "spanish virtual receptionist"],
          "h": ["Bilingual AI Receptionist", "English and Spanish 24/7", "Your Customers' Language", "Free 14-Day Trial",
                "Less Than a Day's Salary", "Live in 10 Minutes"],
          "d": ["Answers every call and message in English or Spanish and books into your calendar.",
                "Salons, clinics, auto shops and more. Free 14-day trial, no credit card needed."],
          "path": ["bilingual", "ai"]},
     ]},
]


def _market_campaigns() -> list[dict]:
    """Кампании рынков ЕС из app/ad_markets/<код>.py (CAMPAIGN)."""
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from app.ad_markets import load
    return [mod.CAMPAIGN for mod in load().values()]


CAMPAIGNS += _market_campaigns()


def check_limits() -> list[str]:
    errors = []
    for c in CAMPAIGNS:
        for g in c["groups"]:
            errors += [f"H>30 {g['name']}: {h}" for h in g["h"] if len(h) > 30]
            errors += [f"D>90 {g['name']}: {d}" for d in g["d"] if len(d) > 90]
            errors += [f"path>15 {g['name']}: {p}" for p in g["path"] if len(p) > 15]
            if not 3 <= len(g["h"]) <= 15 or not 2 <= len(g["d"]) <= 4:
                errors.append(f"count {g['name']}")
    return errors


def build(domain: str, out: Path) -> int:
    domain = domain.strip().rstrip("/")
    if not domain.startswith("http"):
        domain = "https://" + domain
    header = (["Campaign", "Campaign Type", "Networks", "Budget", "Budget type", "Bid Strategy Type", "Campaign Status",
               "Ad Group", "Ad Group Status", "Keyword", "Criterion Type", "Final URL", "Path 1", "Path 2"]
              + [f"Headline {i}" for i in range(1, 16)] + [f"Description {i}" for i in range(1, 5)] + ["Ad type", "Status",
                                                                                                       "Notes"])
    rows = []
    blank = {h: "" for h in header}
    for c in CAMPAIGNS:
        camp = c["name"]
        rows.append({**blank, "Campaign": camp, "Campaign Type": "Search", "Networks": "Google search",
                     "Budget": c["budget"], "Budget type": "Daily", "Bid Strategy Type": "Maximize clicks",
                     "Campaign Status": "Paused", "Notes": f"Locations: {c['geo']} | Languages: {c['lang']}"})
        for neg in c["negatives"]:
            rows.append({**blank, "Campaign": camp, "Keyword": neg, "Criterion Type": "Negative Phrase"})
        for g in c["groups"]:
            url = f"{domain}/l/{g['slug']}?utm_source=google&utm_medium=cpc&utm_campaign={g['slug']}&utm_term={{keyword}}"
            rows.append({**blank, "Campaign": camp, "Ad Group": g["name"], "Ad Group Status": "Enabled"})
            for kw in g["kw"]:
                rows.append({**blank, "Campaign": camp, "Ad Group": g["name"], "Keyword": kw, "Criterion Type": "Phrase",
                             "Final URL": url})
                rows.append({**blank, "Campaign": camp, "Ad Group": g["name"], "Keyword": kw, "Criterion Type": "Exact",
                             "Final URL": url})
            ad = {**blank, "Campaign": camp, "Ad Group": g["name"], "Ad type": "Responsive search ad", "Status": "Enabled",
                  "Final URL": url, "Path 1": g["path"][0], "Path 2": g["path"][1]}
            for i, h in enumerate(g["h"], 1):
                ad[f"Headline {i}"] = h
            for i, d in enumerate(g["d"], 1):
                ad[f"Description {i}"] = d
            rows.append(ad)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=header)
        w.writeheader()
        w.writerows(rows)
    return len(rows)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--domain", required=True, help="домен сайта, например citafox.com")
    ap.add_argument("--out", default=str(Path(__file__).parent / "google-ads-import.csv"))
    a = ap.parse_args()
    errs = check_limits()
    if errs:
        raise SystemExit("Превышены лимиты Google Ads:\n" + "\n".join(errs))
    print(build(a.domain, Path(a.out)), "строк →", a.out)
