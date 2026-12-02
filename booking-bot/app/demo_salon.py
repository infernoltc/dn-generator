"""Демо-салон для рекламных страниц парикмахерских и барбершопов (/b/demo-salon).

Вымышленный салон: без настоящего адреса и телефона. Записи в нём никому не уходят.
"""
from __future__ import annotations

DEMO_SALON = {
    "name": "Salón Lumière (demo)",
    "bot_name": "Lucía",
    "business_type": "hair salon",
    "staff_label": "stylist",
    "medical": False,
    "country": "Spain",
    "timezone": "Europe/Madrid",
    "emergency_number": "112",
    "currency": "EUR",
    "languages": ["es", "ca", "en", "ru"],
    "address": "Barcelona (salón de demostración)",
    "phone_human": "",
    "website": "",
    "slot_step_minutes": 15,
    "min_notice_minutes": 60,
    "booking_horizon_days": 30,
    "hours": {"mon": [["10:00", "20:00"]], "tue": [["10:00", "20:00"]], "wed": [["10:00", "20:00"]],
              "thu": [["10:00", "20:00"]], "fri": [["10:00", "20:00"]], "sat": [["10:00", "16:00"]], "sun": []},
    "closed_dates": [],
    "insurances_accepted": [],
    "services": [
        {"id": "haircut_women", "name": {"es": "Corte mujer", "en": "Women's haircut", "ru": "Женская стрижка"},
         "duration_min": 60, "price": "35 €"},
        {"id": "haircut_men", "name": {"es": "Corte hombre", "en": "Men's haircut", "ru": "Мужская стрижка"},
         "duration_min": 30, "price": "18 €"},
        {"id": "beard", "name": {"es": "Arreglo de barba", "en": "Beard trim", "ru": "Стрижка бороды"},
         "duration_min": 20, "price": "12 €"},
        {"id": "coloring", "name": {"es": "Coloración", "en": "Hair coloring", "ru": "Окрашивание"},
         "duration_min": 120, "price": "desde 55 €", "notes": "Final price depends on hair length."},
        {"id": "balayage", "name": {"es": "Mechas balayage", "en": "Balayage", "ru": "Балаяж"},
         "duration_min": 150, "price": "95 €"},
        {"id": "color_consult", "name": {"es": "Consulta de color", "en": "Colour consultation",
                                         "ru": "Консультация по окрашиванию"},
         "duration_min": 15, "price": "gratis"},
        {"id": "blowdry", "name": {"es": "Peinado", "en": "Blow-dry / styling", "ru": "Укладка"},
         "duration_min": 45, "price": "25 €"},
        {"id": "kids_haircut", "name": {"es": "Corte infantil", "en": "Kids haircut", "ru": "Детская стрижка"},
         "duration_min": 30, "price": "14 €"},
    ],
    "staff": [
        {"id": "marta", "name": "Marta", "role": "", "languages": ["es", "ca"],
         "services": ["haircut_women", "coloring", "balayage", "color_consult", "blowdry"]},
        {"id": "jordi", "name": "Jordi", "role": "", "languages": ["es", "ca", "en"],
         "services": ["haircut_men", "beard", "kids_haircut", "blowdry"]},
        {"id": "anna", "name": "Anna", "role": "", "languages": ["ru", "en", "es"],
         "services": ["haircut_women", "haircut_men", "coloring", "color_consult", "blowdry", "kids_haircut"]},
    ],
    "faq": [
        "Pago: tarjeta, efectivo o Bizum.",
        "Cancelaciones: avisar con 24 horas de antelación, por favor.",
        "Tarjetas regalo: sí, se compran en el salón.",
        "No se admiten mascotas.",
        "Este es un salón de demostración de CitaFox: las citas son de prueba.",
    ],
    "booking_rules": "For balayage or bleaching, if the client is unsure, offer the free 15-minute colour consultation "
                     "first. Coloring prices depend on hair length: say the stylist will confirm.",
}
