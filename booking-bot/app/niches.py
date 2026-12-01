"""Шаблоны ниш и пресеты стран для быстрой регистрации.

Шаблон = готовые услуги, правила записи для бота и типичный график.
Владелец всё правит в кабинете; шаблон нужен, чтобы бот заработал за минуты.
"""
from __future__ import annotations

import copy

WEEKDAYS_FULL = {"mon": ["10:00", "20:00"], "tue": ["10:00", "20:00"], "wed": ["10:00", "20:00"],
                 "thu": ["10:00", "20:00"], "fri": ["10:00", "20:00"], "sat": ["10:00", "16:00"], "sun": None}
OFFICE = {"mon": ["09:00", "19:00"], "tue": ["09:00", "19:00"], "wed": ["09:00", "19:00"],
          "thu": ["09:00", "19:00"], "fri": ["09:00", "18:00"], "sat": None, "sun": None}


def _svc(sid: str, ru: str, en: str, es: str, minutes: int, price: str = "", notes: str = "") -> dict:
    return {"id": sid, "name": {"ru": ru, "en": en, "es": es}, "duration_min": minutes, "price": price, "notes": notes}


NICHES: dict[str, dict] = {
    "nails": {
        "label": {"ru": "Маникюр и педикюр", "en": "Nails (manicure, pedicure)", "es": "Manicura y pedicura"},
        "icon": "💅", "business_type": "nail salon", "staff_label": "nail technician", "medical": False,
        "hours": WEEKDAYS_FULL, "slot_step_minutes": 15, "min_notice_minutes": 60,
        "services": [
            _svc("manicure", "Маникюр с покрытием гель-лак", "Gel manicure", "Manicura semipermanente", 90),
            _svc("manicure_basic", "Маникюр без покрытия", "Basic manicure", "Manicura básica", 45),
            _svc("pedicure", "Педикюр с покрытием", "Gel pedicure", "Pedicura semipermanente", 90),
            _svc("extension", "Наращивание ногтей", "Nail extensions", "Uñas acrílicas / gel", 150),
            _svc("removal", "Снятие покрытия", "Gel removal", "Retirada de esmalte", 30),
        ],
        "booking_rules": "If the client wants a manicure and a pedicure, book them one after another (two bookings). "
                         "If they have an old coating from another salon, mention that removal may add time.",
    },
    "hair": {
        "label": {"ru": "Парикмахерская / салон красоты", "en": "Hair salon", "es": "Peluquería"},
        "icon": "💇", "business_type": "hair salon", "staff_label": "stylist", "medical": False,
        "hours": WEEKDAYS_FULL, "slot_step_minutes": 15, "min_notice_minutes": 60,
        "services": [
            _svc("haircut_women", "Женская стрижка", "Women's haircut", "Corte mujer", 60),
            _svc("haircut_men", "Мужская стрижка", "Men's haircut", "Corte hombre", 30),
            _svc("coloring", "Окрашивание", "Hair coloring", "Coloración", 120, notes="Final price depends on hair length."),
            _svc("blowdry", "Укладка", "Blow-dry / styling", "Peinado", 45),
            _svc("kids_haircut", "Детская стрижка", "Kids haircut", "Corte infantil", 30),
        ],
        "booking_rules": "For complex coloring (balayage, bleaching) suggest a short consultation if the client is unsure. "
                         "Prices for coloring depend on hair length: say the stylist will confirm.",
    },
    "barber": {
        "label": {"ru": "Барбершоп", "en": "Barbershop", "es": "Barbería"},
        "icon": "💈", "business_type": "barbershop", "staff_label": "barber", "medical": False,
        "hours": {**WEEKDAYS_FULL, "sun": ["11:00", "17:00"]}, "slot_step_minutes": 15, "min_notice_minutes": 30,
        "services": [
            _svc("haircut", "Мужская стрижка", "Haircut", "Corte de pelo", 45),
            _svc("beard", "Оформление бороды", "Beard trim", "Arreglo de barba", 30),
            _svc("combo", "Стрижка + борода", "Haircut + beard", "Corte + barba", 60),
            _svc("buzz", "Стрижка машинкой", "Buzz cut", "Rapado", 20),
            _svc("kids", "Детская стрижка", "Kids haircut", "Corte infantil", 30),
        ],
        "booking_rules": "Clients often want 'the same barber as last time': ask the barber's name and pass staff_id.",
    },
    "cosmetology": {
        "label": {"ru": "Косметология", "en": "Cosmetology / skincare", "es": "Estética / cosmetología"},
        "icon": "✨", "business_type": "cosmetology clinic", "staff_label": "cosmetologist", "medical": True,
        "hours": WEEKDAYS_FULL, "slot_step_minutes": 15, "min_notice_minutes": 120,
        "services": [
            _svc("consultation", "Консультация косметолога", "Consultation", "Consulta", 30),
            _svc("facial_cleaning", "Чистка лица", "Facial cleansing", "Limpieza facial", 60),
            _svc("peeling", "Пилинг", "Chemical peel", "Peeling", 45),
            _svc("injections", "Инъекционные процедуры (после консультации)", "Injectables (after consultation)",
                 "Tratamientos inyectables (tras consulta)", 45),
        ],
        "booking_rules": "Injectables and medical procedures are booked only after a consultation: if the client never had "
                         "one here, book `consultation` first. Do not discuss contraindications: the specialist will.",
    },
    "dental": {
        "label": {"ru": "Стоматология", "en": "Dental clinic", "es": "Clínica dental"},
        "icon": "🦷", "business_type": "dental clinic", "staff_label": "dentist", "medical": True,
        "hours": OFFICE, "slot_step_minutes": 15, "min_notice_minutes": 120,
        "services": [
            _svc("first_visit", "Первичный осмотр", "First visit / check-up", "Primera visita / revisión", 30),
            _svc("cleaning", "Профессиональная чистка", "Dental cleaning", "Limpieza dental", 45),
            _svc("emergency", "Срочный приём (острая боль)", "Dental emergency", "Urgencia dental", 30),
            _svc("implant_consultation", "Консультация по имплантам", "Implant consultation", "Consulta de implantes", 30),
            _svc("ortho_consultation", "Консультация ортодонта", "Orthodontic consultation", "Consulta de ortodoncia", 30),
        ],
        "booking_rules": "Any treatment whose duration depends on a diagnosis (caries, fillings, root canal, crowns, extractions, "
                         "implants, braces, non-urgent pain) -> book `first_visit` or the matching consultation. Acute pain, "
                         "broken tooth, swelling -> `emergency`, earliest slot.",
    },
    "massage": {
        "label": {"ru": "Массаж / физиотерапия", "en": "Massage / physiotherapy", "es": "Masaje / fisioterapia"},
        "icon": "💆", "business_type": "massage and physiotherapy studio", "staff_label": "therapist", "medical": True,
        "hours": WEEKDAYS_FULL, "slot_step_minutes": 15, "min_notice_minutes": 60,
        "services": [
            _svc("massage_60", "Массаж 60 минут", "Massage 60 min", "Masaje 60 min", 60),
            _svc("massage_90", "Массаж 90 минут", "Massage 90 min", "Masaje 90 min", 90),
            _svc("physio_first", "Физиотерапия: первичный приём", "Physiotherapy: first session", "Fisioterapia: primera sesión", 60),
            _svc("physio", "Физиотерапия: повторный приём", "Physiotherapy: follow-up", "Fisioterapia: sesión", 45),
        ],
        "booking_rules": "First-time physiotherapy patients -> `physio_first`. Ask if they prefer a specific therapist.",
    },
    "psychologist": {
        "label": {"ru": "Психолог / психотерапевт", "en": "Psychologist / therapist", "es": "Psicólogo / terapeuta"},
        "icon": "🧠", "business_type": "psychology practice", "staff_label": "psychologist", "medical": True,
        "hours": OFFICE, "slot_step_minutes": 30, "min_notice_minutes": 720,
        "services": [
            _svc("first_session", "Первая консультация", "First session", "Primera sesión", 60),
            _svc("session", "Сессия", "Session", "Sesión", 50),
            _svc("online_session", "Онлайн-сессия", "Online session", "Sesión online", 50),
            _svc("couple", "Парная консультация", "Couples session", "Terapia de pareja", 80),
        ],
        "booking_rules": "Be especially calm and discreet. Never ask what the problem is in detail; a few words are enough. "
                         "If the person mentions suicidal thoughts or being in danger, give the emergency number immediately "
                         "and leave an urgent callback.",
    },
    "tutor": {
        "label": {"ru": "Репетитор / школа / курсы", "en": "Tutor / school / courses", "es": "Profesor / academia"},
        "icon": "📚", "business_type": "tutoring and language school", "staff_label": "teacher", "medical": False,
        "hours": {"mon": ["09:00", "21:00"], "tue": ["09:00", "21:00"], "wed": ["09:00", "21:00"], "thu": ["09:00", "21:00"],
                  "fri": ["09:00", "20:00"], "sat": ["10:00", "15:00"], "sun": None},
        "slot_step_minutes": 30, "min_notice_minutes": 180,
        "services": [
            _svc("trial_lesson", "Пробный урок", "Trial lesson", "Clase de prueba", 30),
            _svc("lesson_60", "Индивидуальный урок 60 мин", "Private lesson 60 min", "Clase individual 60 min", 60),
            _svc("lesson_90", "Индивидуальный урок 90 мин", "Private lesson 90 min", "Clase individual 90 min", 90),
            _svc("exam_prep", "Подготовка к экзамену", "Exam preparation", "Preparación de exámenes", 60),
        ],
        "booking_rules": "New students start with `trial_lesson`. Ask the student's level and age (child/adult) and put it in notes.",
    },
    "fitness": {
        "label": {"ru": "Фитнес / йога / персональный тренер", "en": "Fitness / yoga / personal trainer",
                  "es": "Fitness / yoga / entrenador"},
        "icon": "🏋️", "business_type": "fitness studio", "staff_label": "trainer", "medical": False,
        "hours": {d: ["07:00", "21:00"] for d in ["mon", "tue", "wed", "thu", "fri"]} | {"sat": ["09:00", "14:00"], "sun": None},
        "slot_step_minutes": 30, "min_notice_minutes": 120,
        "services": [
            _svc("trial", "Пробная тренировка", "Trial session", "Sesión de prueba", 60),
            _svc("personal", "Персональная тренировка", "Personal training", "Entrenamiento personal", 60),
            _svc("yoga_private", "Индивидуальная йога", "Private yoga", "Yoga individual", 60),
        ],
        "booking_rules": "New clients start with `trial`. Ask about goals in a few words and put them in notes.",
    },
    "auto": {
        "label": {"ru": "Автосервис", "en": "Car service / garage", "es": "Taller mecánico"},
        "icon": "🚗", "business_type": "car repair shop", "staff_label": "mechanic", "medical": False,
        "hours": OFFICE, "slot_step_minutes": 30, "min_notice_minutes": 120,
        "services": [
            _svc("diagnostics", "Диагностика", "Diagnostics", "Diagnóstico", 60),
            _svc("oil_change", "Замена масла", "Oil change", "Cambio de aceite", 45),
            _svc("tires", "Шиномонтаж", "Tyre change", "Cambio de neumáticos", 45),
            _svc("service", "Плановое ТО", "Scheduled maintenance", "Revisión / mantenimiento", 120),
        ],
        "booking_rules": "Always ask the car make, model and year and put them in notes. Unknown problems -> `diagnostics`; "
                         "the final repair price is given after diagnostics.",
    },
    "pets": {
        "label": {"ru": "Груминг / ветеринария", "en": "Pet grooming / vet", "es": "Peluquería canina / veterinario"},
        "icon": "🐾", "business_type": "pet grooming and vet clinic", "staff_label": "specialist", "medical": False,
        "hours": WEEKDAYS_FULL, "slot_step_minutes": 15, "min_notice_minutes": 120,
        "services": [
            _svc("grooming_small", "Груминг (маленькая собака)", "Grooming (small dog)", "Peluquería perro pequeño", 60),
            _svc("grooming_large", "Груминг (крупная собака)", "Grooming (large dog)", "Peluquería perro grande", 120),
            _svc("cat_grooming", "Груминг кошки", "Cat grooming", "Peluquería gato", 60),
            _svc("vet_visit", "Приём ветеринара", "Vet consultation", "Consulta veterinaria", 30),
        ],
        "booking_rules": "Ask the pet's species, breed and approximate weight and put them in notes. If an animal is in "
                         "serious danger (poisoning, injury, can't breathe), tell them to go to the nearest 24h vet emergency now.",
    },
    "tattoo": {
        "label": {"ru": "Тату / пирсинг", "en": "Tattoo / piercing", "es": "Tatuajes / piercing"},
        "icon": "🖋️", "business_type": "tattoo and piercing studio", "staff_label": "artist", "medical": False,
        "hours": {d: ["12:00", "20:00"] for d in ["tue", "wed", "thu", "fri", "sat"]} | {"mon": None, "sun": None},
        "slot_step_minutes": 30, "min_notice_minutes": 1440,
        "services": [
            _svc("consultation", "Консультация по эскизу", "Design consultation", "Consulta de diseño", 30),
            _svc("small_tattoo", "Небольшая тату (до 2 часов)", "Small tattoo (up to 2 h)", "Tatuaje pequeño (hasta 2 h)", 120),
            _svc("piercing", "Пирсинг", "Piercing", "Piercing", 30),
        ],
        "booking_rules": "Large tattoos are only booked after a `consultation`. Clients must be adults: if they say they are "
                         "under 18, explain it is not possible.",
    },
    "other": {
        "label": {"ru": "Другое", "en": "Other", "es": "Otro"},
        "icon": "📅", "business_type": "service business", "staff_label": "specialist", "medical": False,
        "hours": OFFICE, "slot_step_minutes": 30, "min_notice_minutes": 60,
        "services": [_svc("appointment", "Приём / встреча", "Appointment", "Cita", 60)],
        "booking_rules": "",
    },
}

# страна → часовой пояс, экстренный номер, валюта, язык по умолчанию
COUNTRIES: dict[str, dict] = {
    "ES": {"name": {"ru": "Испания", "en": "Spain", "es": "España", "de": "Spanien", "nl": "Spanje", "fi": "Espanja", "fr": "Espagne", "it": "Spagna", "pt": "Espanha"}, "tz": "Europe/Madrid", "emergency": "112", "currency": "EUR", "lang": "es"},
    "PT": {"name": {"ru": "Португалия", "en": "Portugal", "es": "Portugal", "de": "Portugal", "nl": "Portugal", "fi": "Portugali", "fr": "Portugal", "it": "Portogallo", "pt": "Portugal"}, "tz": "Europe/Lisbon", "emergency": "112", "currency": "EUR", "lang": "pt"},
    "FR": {"name": {"ru": "Франция", "en": "France", "es": "Francia", "de": "Frankreich", "nl": "Frankrijk", "fi": "Ranska", "fr": "France", "it": "Francia", "pt": "França"}, "tz": "Europe/Paris", "emergency": "112", "currency": "EUR", "lang": "fr"},
    "DE": {"name": {"ru": "Германия", "en": "Germany", "es": "Alemania", "de": "Deutschland", "nl": "Duitsland", "fi": "Saksa", "fr": "Allemagne", "it": "Germania", "pt": "Alemanha"}, "tz": "Europe/Berlin", "emergency": "112", "currency": "EUR", "lang": "de"},
    "AT": {"name": {"ru": "Австрия", "en": "Austria", "es": "Austria", "de": "Österreich", "nl": "Oostenrijk", "fi": "Itävalta", "fr": "Autriche", "it": "Austria", "pt": "Áustria"}, "tz": "Europe/Vienna", "emergency": "112", "currency": "EUR", "lang": "de"},
    "IT": {"name": {"ru": "Италия", "en": "Italy", "es": "Italia", "de": "Italien", "nl": "Italië", "fi": "Italia", "fr": "Italie", "it": "Italia", "pt": "Itália"}, "tz": "Europe/Rome", "emergency": "112", "currency": "EUR", "lang": "it"},
    "NL": {"name": {"ru": "Нидерланды", "en": "Netherlands", "es": "Países Bajos", "de": "Niederlande", "nl": "Nederland", "fi": "Alankomaat", "fr": "Pays-Bas", "it": "Paesi Bassi", "pt": "Países Baixos"}, "tz": "Europe/Amsterdam", "emergency": "112", "currency": "EUR", "lang": "nl"},
    "BE": {"name": {"ru": "Бельгия", "en": "Belgium", "es": "Bélgica", "de": "Belgien", "nl": "België", "fi": "Belgia", "fr": "Belgique", "it": "Belgio", "pt": "Bélgica"}, "tz": "Europe/Brussels", "emergency": "112", "currency": "EUR", "lang": "nl"},
    "LU": {"name": {"ru": "Люксембург", "en": "Luxembourg", "es": "Luxemburgo", "de": "Luxemburg", "nl": "Luxemburg", "fi": "Luxemburg", "fr": "Luxembourg", "it": "Lussemburgo", "pt": "Luxemburgo"}, "tz": "Europe/Luxembourg", "emergency": "112", "currency": "EUR", "lang": "fr"},
    "CH": {"name": {"ru": "Швейцария", "en": "Switzerland", "es": "Suiza", "de": "Schweiz", "nl": "Zwitserland", "fi": "Sveitsi", "fr": "Suisse", "it": "Svizzera", "pt": "Suíça"}, "tz": "Europe/Zurich", "emergency": "112", "currency": "CHF", "lang": "de"},
    "SE": {"name": {"ru": "Швеция", "en": "Sweden", "es": "Suecia", "de": "Schweden", "nl": "Zweden", "fi": "Ruotsi", "fr": "Suède", "it": "Svezia", "pt": "Suécia"}, "tz": "Europe/Stockholm", "emergency": "112", "currency": "SEK", "lang": "sv"},
    "DK": {"name": {"ru": "Дания", "en": "Denmark", "es": "Dinamarca", "de": "Dänemark", "nl": "Denemarken", "fi": "Tanska", "fr": "Danemark", "it": "Danimarca", "pt": "Dinamarca"}, "tz": "Europe/Copenhagen", "emergency": "112", "currency": "DKK", "lang": "da"},
    "PL": {"name": {"ru": "Польша", "en": "Poland", "es": "Polonia", "de": "Polen", "nl": "Polen", "fi": "Puola", "fr": "Pologne", "it": "Polonia", "pt": "Polónia"}, "tz": "Europe/Warsaw", "emergency": "112", "currency": "PLN", "lang": "pl"},
    "CZ": {"name": {"ru": "Чехия", "en": "Czechia", "es": "Chequia", "de": "Tschechien", "nl": "Tsjechië", "fi": "Tšekki", "fr": "Tchéquie", "it": "Cechia", "pt": "Chéquia"}, "tz": "Europe/Prague", "emergency": "112", "currency": "CZK", "lang": "cs"},
    "CY": {"name": {"ru": "Кипр", "en": "Cyprus", "es": "Chipre", "de": "Zypern", "nl": "Cyprus", "fi": "Kypros", "fr": "Chypre", "it": "Cipro", "pt": "Chipre"}, "tz": "Asia/Nicosia", "emergency": "112", "currency": "EUR", "lang": "el"},
    "GR": {"name": {"ru": "Греция", "en": "Greece", "es": "Grecia", "de": "Griechenland", "nl": "Griekenland", "fi": "Kreikka", "fr": "Grèce", "it": "Grecia", "pt": "Grécia"}, "tz": "Europe/Athens", "emergency": "112", "currency": "EUR", "lang": "el"},
    "ME": {"name": {"ru": "Черногория", "en": "Montenegro", "es": "Montenegro", "de": "Montenegro", "nl": "Montenegro", "fi": "Montenegro", "fr": "Monténégro", "it": "Montenegro", "pt": "Montenegro"}, "tz": "Europe/Podgorica", "emergency": "112", "currency": "EUR", "lang": "sr"},
    "RS": {"name": {"ru": "Сербия", "en": "Serbia", "es": "Serbia", "de": "Serbien", "nl": "Servië", "fi": "Serbia", "fr": "Serbie", "it": "Serbia", "pt": "Sérvia"}, "tz": "Europe/Belgrade", "emergency": "194", "currency": "RSD", "lang": "sr"},
    "LV": {"name": {"ru": "Латвия", "en": "Latvia", "es": "Letonia", "de": "Lettland", "nl": "Letland", "fi": "Latvia", "fr": "Lettonie", "it": "Lettonia", "pt": "Letónia"}, "tz": "Europe/Riga", "emergency": "112", "currency": "EUR", "lang": "lv"},
    "LT": {"name": {"ru": "Литва", "en": "Lithuania", "es": "Lituania", "de": "Litauen", "nl": "Litouwen", "fi": "Liettua", "fr": "Lituanie", "it": "Lituania", "pt": "Lituânia"}, "tz": "Europe/Vilnius", "emergency": "112", "currency": "EUR", "lang": "lt"},
    "EE": {"name": {"ru": "Эстония", "en": "Estonia", "es": "Estonia", "de": "Estland", "nl": "Estland", "fi": "Viro", "fr": "Estonie", "it": "Estonia", "pt": "Estónia"}, "tz": "Europe/Tallinn", "emergency": "112", "currency": "EUR", "lang": "et"},
    "FI": {"name": {"ru": "Финляндия", "en": "Finland", "es": "Finlandia", "de": "Finnland", "nl": "Finland", "fi": "Suomi", "fr": "Finlande", "it": "Finlandia", "pt": "Finlândia"}, "tz": "Europe/Helsinki", "emergency": "112", "currency": "EUR", "lang": "fi"},
    "GB": {"name": {"ru": "Великобритания", "en": "United Kingdom", "es": "Reino Unido", "de": "Vereinigtes Königreich", "nl": "Verenigd Koninkrijk", "fi": "Yhdistynyt kuningaskunta", "fr": "Royaume-Uni", "it": "Regno Unito", "pt": "Reino Unido"}, "tz": "Europe/London", "emergency": "999", "currency": "GBP", "lang": "en"},
    "IE": {"name": {"ru": "Ирландия", "en": "Ireland", "es": "Irlanda", "de": "Irland", "nl": "Ierland", "fi": "Irlanti", "fr": "Irlande", "it": "Irlanda", "pt": "Irlanda"}, "tz": "Europe/Dublin", "emergency": "112", "currency": "EUR", "lang": "en"},
    "GE": {"name": {"ru": "Грузия", "en": "Georgia", "es": "Georgia", "de": "Georgien", "nl": "Georgië", "fi": "Georgia", "fr": "Géorgie", "it": "Georgia", "pt": "Geórgia"}, "tz": "Asia/Tbilisi", "emergency": "112", "currency": "GEL", "lang": "ka"},
    "TR": {"name": {"ru": "Турция", "en": "Türkiye", "es": "Turquía", "de": "Türkei", "nl": "Turkije", "fi": "Turkki", "fr": "Turquie", "it": "Turchia", "pt": "Turquia"}, "tz": "Europe/Istanbul", "emergency": "112", "currency": "TRY", "lang": "tr"},
    "IL": {"name": {"ru": "Израиль", "en": "Israel", "es": "Israel", "de": "Israel", "nl": "Israël", "fi": "Israel", "fr": "Israël", "it": "Israele", "pt": "Israel"}, "tz": "Asia/Jerusalem", "emergency": "101", "currency": "ILS", "lang": "he"},
    "AE": {"name": {"ru": "ОАЭ", "en": "UAE", "es": "EAU", "de": "VAE", "nl": "VAE", "fi": "Arabiemiirikunnat", "fr": "Émirats arabes unis", "it": "Emirati Arabi Uniti", "pt": "EAU"}, "tz": "Asia/Dubai", "emergency": "998", "currency": "AED", "lang": "ar"},
    "KZ": {"name": {"ru": "Казахстан", "en": "Kazakhstan", "es": "Kazajistán", "de": "Kasachstan", "nl": "Kazachstan", "fi": "Kazakstan", "fr": "Kazakhstan", "it": "Kazakistan", "pt": "Cazaquistão"}, "tz": "Asia/Almaty", "emergency": "112", "currency": "KZT", "lang": "ru"},
    "US": {"name": {"ru": "США", "en": "United States", "es": "Estados Unidos", "de": "USA", "nl": "Verenigde Staten", "fi": "Yhdysvallat", "fr": "États-Unis", "it": "Stati Uniti", "pt": "Estados Unidos"}, "tz": "America/New_York", "emergency": "911", "currency": "USD", "lang": "en"},
    "CA": {"name": {"ru": "Канада", "en": "Canada", "es": "Canadá", "de": "Kanada", "nl": "Canada", "fi": "Kanada", "fr": "Canada", "it": "Canada", "pt": "Canadá"}, "tz": "America/Toronto", "emergency": "911", "currency": "CAD", "lang": "en"},
    "MX": {"name": {"ru": "Мексика", "en": "Mexico", "es": "México", "de": "Mexiko", "nl": "Mexico", "fi": "Meksiko", "fr": "Mexique", "it": "Messico", "pt": "México"}, "tz": "America/Mexico_City", "emergency": "911", "currency": "MXN", "lang": "es"},
    "AU": {"name": {"ru": "Австралия", "en": "Australia", "es": "Australia", "de": "Australien", "nl": "Australië", "fi": "Australia", "fr": "Australie", "it": "Australia", "pt": "Austrália"}, "tz": "Australia/Sydney", "emergency": "000", "currency": "AUD", "lang": "en"},
    "OTHER": {"name": {"ru": "Другая страна", "en": "Other country", "es": "Otro país", "de": "Anderes Land", "nl": "Ander land", "fi": "Muu maa", "fr": "Autre pays", "it": "Altro paese", "pt": "Outro país"}, "tz": "UTC", "emergency": "112", "currency": "EUR", "lang": "en"},
}


def build_config(niche: str, country: str, business_name: str, client_languages: list[str] | None = None,
                 owner_name: str = "", ui_lang: str = "ru") -> dict:
    """Стартовые настройки нового бизнеса по нише и стране (владелец потом всё правит)."""
    n = copy.deepcopy(NICHES.get(niche) or NICHES["other"])
    c = COUNTRIES.get(country) or COUNTRIES["OTHER"]
    langs = [x for x in (client_languages or []) if x] or [c["lang"]]
    if c["lang"] not in langs:
        langs.insert(0, c["lang"])
    hours = {d: ([v] if v else []) for d, v in n["hours"].items()}
    main = langs[0]
    services = []
    for s in n["services"]:
        name = dict(s["name"])
        # если основной язык клиентов не ru/en/es — модель переведёт сама, но первым ставим английский
        services.append({**s, "name": name})
    return {
        "name": business_name.strip(),
        "bot_name": "Alex" if main not in ("ru", "es") else ("Алиса" if main == "ru" else "Lucía"),
        "business_type": n["business_type"],
        "staff_label": n["staff_label"],
        "medical": n["medical"],
        "booking_rules": n["booking_rules"],
        "country": c["name"]["en"] if country != "OTHER" else "",
        "timezone": c["tz"],
        "emergency_number": c["emergency"],
        "currency": c["currency"],
        "languages": langs,
        "address": "", "phone_human": "", "website": "",
        "slot_step_minutes": n["slot_step_minutes"],
        "min_notice_minutes": n["min_notice_minutes"],
        "booking_horizon_days": 30,
        "hours": hours,
        "closed_dates": [],
        "insurances_accepted": [],
        "services": services,
        "staff": [{"id": "owner", "name": owner_name.strip() or business_name.strip(), "role": "",
                   "services": [s["id"] for s in services], "languages": []}],
        "faq": [],
    }
