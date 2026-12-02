"""Юридические страницы платформы: политика конфиденциальности, условия, правовая информация, cookie.

ВАЖНО: это шаблоны, составленные по требованиям RGPD/GDPR, LOPDGDD, LSSI-CE и CCPA.
Перед запуском их должен проверить юрист. Реквизиты компании берутся из переменных
окружения COMPANY_* — пока они не заданы, на страницах видна пометка «заполните».
"""
from __future__ import annotations

LEGAL_LANGS = ["es", "en", "ru"]
PAGES = ["privacy", "terms", "legal", "cookies"]

TITLES = {
    "es": {"privacy": "Política de privacidad", "terms": "Condiciones del servicio", "legal": "Aviso legal", "cookies": "Política de cookies"},
    "en": {"privacy": "Privacy Policy", "terms": "Terms of Service", "legal": "Legal Notice", "cookies": "Cookie Policy"},
    "ru": {"privacy": "Политика конфиденциальности", "terms": "Условия использования", "legal": "Правовая информация", "cookies": "Политика cookie"},
}
UPDATED = {"es": "Última actualización", "en": "Last updated", "ru": "Обновлено"}
DRAFT = {
    "es": "Borrador: complete los datos de la empresa (variables COMPANY_*) y haga revisar este texto por un abogado antes de publicar.",
    "en": "Draft: fill in the company details (COMPANY_* variables) and have a lawyer review this text before going live.",
    "ru": "Черновик: заполните реквизиты компании (переменные COMPANY_*) и покажите текст юристу перед запуском.",
}

# Субобработчики: кому передаются данные для работы сервиса
SUBPROCESSORS = {
    "es": [("Proveedor de alojamiento en la UE", "servidores y copias de seguridad"),
           ("Anthropic PBC (EE. UU.)", "modelo de IA que genera las respuestas del asistente"),
           ("Twilio Inc. (EE. UU.)", "llamadas telefónicas y SMS, si el negocio los activa"),
           ("Meta Platforms (WhatsApp Business)", "mensajes de WhatsApp, si el negocio lo activa"),
           ("Telegram", "mensajes de Telegram, si el negocio lo activa"),
           ("Stripe Payments Europe", "cobro de suscripciones a los negocios"),
           ("Proveedor de correo electrónico (SMTP)", "correos de confirmación y de restablecimiento de contraseña"),
           ("Google Ireland (Google Ads)", "medición de anuncios, solo con su consentimiento")],
    "en": [("EU hosting provider", "servers and backups"),
           ("Anthropic PBC (USA)", "AI model that generates the assistant's replies"),
           ("Twilio Inc. (USA)", "phone calls and text messages, if the business turns them on"),
           ("Meta Platforms (WhatsApp Business)", "WhatsApp messages, if the business turns them on"),
           ("Telegram", "Telegram messages, if the business turns them on"),
           ("Stripe", "subscription billing for businesses"),
           ("Email provider (SMTP)", "confirmation and password-reset emails"),
           ("Google (Google Ads)", "ad measurement, only with your consent")],
    "ru": [("Хостинг-провайдер в ЕС", "серверы и резервные копии"),
           ("Anthropic PBC (США)", "модель ИИ, которая формирует ответы ассистента"),
           ("Twilio Inc. (США)", "звонки и SMS, если бизнес их подключил"),
           ("Meta Platforms (WhatsApp Business)", "сообщения WhatsApp, если бизнес его подключил"),
           ("Telegram", "сообщения Telegram, если бизнес его подключил"),
           ("Stripe", "оплата подписок бизнесами"),
           ("Почтовый сервис (SMTP)", "письма подтверждения и восстановления пароля"),
           ("Google (Google Ads)", "измерение рекламы, только с вашего согласия")],
}

COOKIES = {
    "es": [("cb_session", "Mantener la sesión iniciada en el panel", "Técnica (necesaria)", "30 días"),
           ("lang", "Recordar el idioma elegido", "Preferencias", "1 año"),
           ("cb_consent", "Recordar su elección sobre cookies", "Técnica (necesaria)", "1 año"),
           ("cb_src", "Saber de qué anuncio llegó (utm, gclid)", "Publicidad — solo con consentimiento", "90 días"),
           ("_gcl_*, Google Ads", "Medir conversiones de anuncios", "Publicidad — solo con consentimiento", "según Google")],
    "en": [("cb_session", "Keep you signed in to the dashboard", "Strictly necessary", "30 days"),
           ("lang", "Remember your language", "Preferences", "1 year"),
           ("cb_consent", "Remember your cookie choice", "Strictly necessary", "1 year"),
           ("cb_src", "Know which ad you came from (utm, gclid)", "Advertising — only with consent", "90 days"),
           ("_gcl_*, Google Ads", "Measure ad conversions", "Advertising — only with consent", "set by Google")],
    "ru": [("cb_session", "Не выходить из кабинета", "Технические (необходимые)", "30 дней"),
           ("lang", "Запомнить выбранный язык", "Предпочтения", "1 год"),
           ("cb_consent", "Запомнить ваш выбор по cookie", "Технические (необходимые)", "1 год"),
           ("cb_src", "Понять, с какой рекламы вы пришли (utm, gclid)", "Реклама — только с согласия", "90 дней"),
           ("_gcl_*, Google Ads", "Измерять конверсии рекламы", "Реклама — только с согласия", "задаёт Google")],
}
COOKIE_HEAD = {"es": ("Nombre", "Para qué", "Tipo", "Duración"), "en": ("Name", "Purpose", "Type", "Duration"),
               "ru": ("Название", "Зачем", "Тип", "Срок")}


PLACEHOLDER = {"es": "[completar]", "en": "[to be completed]", "ru": "[заполнить]"}
# Языки из app/locales: функция (page, c) -> разделы страницы
EXTRA_SECTIONS: dict = {}


# Раздел о данных Google (обязателен для проверки OAuth-приложения в Google, требование Limited Use)
GOOGLE_DATA = {
    "es": ("Datos de Google Calendar", [
        "Si un negocio conecta su Google Calendar, CitaFox solo accede a los eventos de ese calendario: los lee para saber qué horas están ocupadas y crea, cambia o elimina los eventos de las citas hechas a través del asistente. No leemos otros datos de la cuenta de Google, salvo la dirección de correo para mostrar qué calendario está conectado.",
        "No vendemos estos datos, no los usamos para publicidad ni para entrenar modelos de IA y no se los mostramos a personas, salvo que el negocio nos lo pida para darle soporte o lo exija la ley. El negocio puede desconectar el calendario en cualquier momento en su panel o en myaccount.google.com/permissions.",
        "El uso y la transferencia por parte de CitaFox de la información recibida de las API de Google se ajustan a la Política de datos de usuario de los servicios de API de Google, incluidos los requisitos de uso limitado."]),
    "en": ("Google Calendar data", [
        "If a business connects its Google Calendar, CitaFox only accesses that calendar's events: it reads them to know which times are busy and creates, updates or deletes the events for bookings made through the assistant. We read no other Google account data, except the email address to show which calendar is connected.",
        "We do not sell this data, do not use it for advertising or to train AI models, and no person reads it unless the business asks us to for support or the law requires it. The business can disconnect the calendar at any time in its dashboard or at myaccount.google.com/permissions.",
        "CitaFox's use and transfer of information received from Google APIs will adhere to the Google API Services User Data Policy, including the Limited Use requirements."]),
    "ru": ("Данные Google Календаря", [
        "Если бизнес подключает свой Google Календарь, CitaFox получает доступ только к событиям этого календаря: читает их, чтобы знать, какое время занято, и создаёт, меняет или удаляет события записей, сделанных через ассистента. Других данных аккаунта Google мы не читаем, кроме адреса почты, чтобы показать, какой календарь подключён.",
        "Мы не продаём эти данные, не используем их для рекламы и обучения моделей ИИ, и их не читают люди, кроме случаев, когда бизнес сам просит нас помочь или этого требует закон. Бизнес может отключить календарь в любой момент в кабинете или на myaccount.google.com/permissions.",
        "Использование и передача CitaFox информации, полученной через API Google, соответствуют Политике в отношении пользовательских данных сервисов Google API, включая требования ограниченного использования (Limited Use)."]),
    "de": ("Daten aus Google Kalender", [
        "Verbindet ein Unternehmen seinen Google Kalender, greift CitaFox nur auf die Termine dieses Kalenders zu: Es liest sie, um belegte Zeiten zu erkennen, und erstellt, ändert oder löscht die Termine für Buchungen über den Assistenten. Weitere Daten des Google-Kontos lesen wir nicht, außer der E-Mail-Adresse, um anzuzeigen, welcher Kalender verbunden ist.",
        "Wir verkaufen diese Daten nicht, nutzen sie weder für Werbung noch zum Training von KI-Modellen, und kein Mensch liest sie, es sei denn, das Unternehmen bittet uns um Support oder das Gesetz verlangt es. Das Unternehmen kann den Kalender jederzeit im Dashboard oder unter myaccount.google.com/permissions trennen.",
        "Die Nutzung und Weitergabe von Informationen, die CitaFox über Google-APIs erhält, entspricht der Google API Services User Data Policy, einschließlich der Anforderungen zur eingeschränkten Nutzung (Limited Use)."]),
    "nl": ("Gegevens uit Google Agenda", [
        "Als een bedrijf zijn Google Agenda koppelt, heeft CitaFox alleen toegang tot de afspraken in die agenda: het leest ze om te zien welke tijden bezet zijn en maakt, wijzigt of verwijdert de afspraken die via de assistent zijn geboekt. Andere gegevens van het Google-account lezen we niet, behalve het e-mailadres om te tonen welke agenda gekoppeld is.",
        "We verkopen deze gegevens niet, gebruiken ze niet voor advertenties of om AI-modellen te trainen, en geen mens leest ze, tenzij het bedrijf ons om support vraagt of de wet het vereist. Het bedrijf kan de agenda altijd ontkoppelen in het dashboard of via myaccount.google.com/permissions.",
        "Het gebruik en de overdracht door CitaFox van informatie die via Google API's wordt ontvangen, voldoen aan het Google API Services User Data Policy, inclusief de vereisten voor beperkt gebruik (Limited Use)."]),
    "fi": ("Google-kalenterin tiedot", [
        "Jos yritys yhdistää Google-kalenterinsa, CitaFox käyttää vain kalenterin tapahtumia: se lukee ne nähdäkseen varatut ajat sekä luo, muuttaa tai poistaa avustajan kautta tehtyjen varausten tapahtumat. Muita Google-tilin tietoja emme lue, paitsi sähköpostiosoitteen, jotta näytämme, mikä kalenteri on yhdistetty.",
        "Emme myy näitä tietoja emmekä käytä niitä mainontaan tai tekoälymallien kouluttamiseen, eikä niitä lue kukaan, ellei yritys pyydä tukea tai laki sitä edellytä. Yritys voi katkaista kalenterin yhteyden milloin tahansa hallintapaneelista tai osoitteessa myaccount.google.com/permissions.",
        "CitaFoxin Google-rajapinnoista saamien tietojen käyttö ja siirto noudattavat Google API Services User Data Policya, mukaan lukien rajoitetun käytön (Limited Use) vaatimukset."]),
    "fr": ("Données de Google Agenda", [
        "Si un établissement connecte son Google Agenda, CitaFox accède uniquement aux événements de cet agenda : il les lit pour savoir quels créneaux sont occupés et crée, modifie ou supprime les événements des rendez-vous pris via l'assistant. Nous ne lisons aucune autre donnée du compte Google, sauf l'adresse e-mail pour indiquer quel agenda est connecté.",
        "Nous ne vendons pas ces données, ne les utilisons ni pour la publicité ni pour entraîner des modèles d'IA, et personne ne les lit, sauf si l'établissement nous le demande pour une assistance ou si la loi l'exige. L'établissement peut déconnecter l'agenda à tout moment depuis son tableau de bord ou sur myaccount.google.com/permissions.",
        "L'utilisation et le transfert par CitaFox des informations reçues des API Google respectent la Google API Services User Data Policy, y compris les exigences d'utilisation limitée (Limited Use)."]),
    "it": ("Dati di Google Calendar", [
        "Se un'attività collega il proprio Google Calendar, CitaFox accede solo agli eventi di quel calendario: li legge per sapere quali orari sono occupati e crea, modifica o elimina gli eventi delle prenotazioni fatte tramite l'assistente. Non leggiamo altri dati dell'account Google, tranne l'indirizzo e-mail per mostrare quale calendario è collegato.",
        "Non vendiamo questi dati, non li usiamo per pubblicità né per addestrare modelli di IA, e nessuna persona li legge, salvo richiesta di assistenza dell'attività o obbligo di legge. L'attività può scollegare il calendario in qualsiasi momento dal pannello o da myaccount.google.com/permissions.",
        "L'uso e il trasferimento da parte di CitaFox delle informazioni ricevute dalle API di Google rispettano la Google API Services User Data Policy, inclusi i requisiti di uso limitato (Limited Use)."]),
    "pt": ("Dados do Google Calendar", [
        "Se um negócio ligar o seu Google Calendar, o CitaFox acede apenas aos eventos desse calendário: lê-os para saber que horários estão ocupados e cria, altera ou elimina os eventos das marcações feitas através do assistente. Não lemos outros dados da conta Google, exceto o endereço de e-mail para mostrar que calendário está ligado.",
        "Não vendemos estes dados, não os usamos para publicidade nem para treinar modelos de IA, e nenhuma pessoa os lê, salvo pedido de apoio do negócio ou obrigação legal. O negócio pode desligar o calendário a qualquer momento no painel ou em myaccount.google.com/permissions.",
        "A utilização e a transferência pelo CitaFox de informações recebidas das API Google cumprem a Google API Services User Data Policy, incluindo os requisitos de utilização limitada (Limited Use)."]),
}


def sections(lang: str, page: str, c: dict) -> list[tuple[str, list[str]]]:
    """Текст страницы: [(заголовок, [абзацы])]. c — реквизиты компании."""
    result = EXTRA_SECTIONS[lang](page, c) if lang in EXTRA_SECTIONS else _sections(lang, page, c)
    if page == "privacy":
        result = list(result) + [GOOGLE_DATA.get(lang) or GOOGLE_DATA["en"]]
    return result


def _sections(lang: str, page: str, c: dict) -> list[tuple[str, list[str]]]:
    n, tid, addr, mail, ctry = c["name"], c["tax_id"], c["address"], c["email"], c["country"]
    if lang == "es":
        return {
            "legal": [
                ("Titular del sitio", [f"{n}, NIF {tid}, con domicilio en {addr} ({ctry}). Correo electrónico: {mail}.",
                                       "Este aviso cumple la Ley 34/2002 de Servicios de la Sociedad de la Información (LSSI-CE)."]),
                ("Objeto", ["CitaFox es un servicio de software que permite a negocios atender a sus clientes y gestionar citas mediante un asistente de inteligencia artificial."]),
                ("Propiedad intelectual", ["El software, los textos y el diseño del sitio pertenecen al titular. Las marcas de terceros citadas pertenecen a sus propietarios."]),
                ("Responsabilidad", ["El titular no responde de los contenidos que cada negocio configura en su asistente (servicios, precios, horarios), que son responsabilidad de dicho negocio."]),
                ("Ley aplicable", ["Se aplica la legislación española. Para consumidores, son competentes los juzgados de su domicilio."]),
            ],
            "privacy": [
                ("Quién trata sus datos", [f"Responsable: {n}, NIF {tid}, {addr}. Contacto: {mail}."]
                 + ([f"Representante en la UE (art. 27 RGPD): {c['eu_rep']}."] if c.get("eu_rep") else []) + [
                                          "Si usted es cliente de un negocio que usa CitaFox (por ejemplo, pide cita en una peluquería), el responsable de sus datos es ese negocio, y nosotros los tratamos por su cuenta como encargado del tratamiento (art. 28 RGPD)."]),
                ("Qué datos tratamos", ["Negocios: nombre y correo de la cuenta, datos del negocio, datos de facturación.",
                                        "Clientes de los negocios: nombre, teléfono, servicio y motivo breve de la cita, idioma y el contenido de la conversación con el asistente.",
                                        "Visitantes de la web: datos técnicos y, solo con su consentimiento, el origen publicitario de la visita."]),
                ("Para qué y con qué base legal", ["Prestar el servicio contratado (ejecución del contrato, art. 6.1.b RGPD).",
                                                   "Enviar correos necesarios: confirmación de cuenta y restablecimiento de contraseña (ejecución del contrato).",
                                                   "Facturación y obligaciones legales (art. 6.1.c RGPD).",
                                                   "Medir anuncios (consentimiento, art. 6.1.a RGPD), que puede retirar en cualquier momento.",
                                                   "El asistente pide solo los datos necesarios para la cita y no solicita historiales médicos ni datos de pago."]),
                ("Cuánto tiempo los guardamos", ["Las conversaciones con el asistente se guardan solo en memoria y se borran como máximo a las pocas horas.",
                                                 "Las citas y cuentas, mientras dure el contrato y, después, lo que exija la ley (por ejemplo, datos de facturación)."]),
                ("A quién se comunican", ["No vendemos datos. Para prestar el servicio usamos estos proveedores (encargados o subencargados):"]),
                ("Transferencias internacionales", ["Algunos proveedores están en EE. UU. Las transferencias se amparan en el Marco de Privacidad de Datos UE-EE. UU. o en cláusulas contractuales tipo de la Comisión Europea."]),
                ("Sus derechos", [f"Puede pedir acceso, rectificación, supresión, oposición, limitación y portabilidad escribiendo a {mail}. Si su cita es con un negocio, también puede dirigirse a él directamente.",
                                  "Si cree que no hemos atendido bien su solicitud, puede reclamar ante la Agencia Española de Protección de Datos (www.aepd.es)."]),
            ],
            "terms": [
                ("El servicio", ["CitaFox ofrece un asistente de IA que atiende a los clientes del negocio por chat, mensajería y teléfono, y gestiona citas en su agenda."]),
                ("Prueba y suscripción", ["Los primeros 14 días son gratuitos y sin tarjeta. Después, el servicio se presta mediante suscripción mensual según el plan elegido. Cada plan incluye un número de conversaciones (y, en su caso, minutos de llamadas) al mes, indicado en la página de precios; el uso por encima se factura en la siguiente factura a la tarifa publicada allí, y se le avisa por email al llegar al 80% y al 100%. Puede cancelar en cualquier momento; la cancelación surte efecto al final del periodo pagado.",
                                          "Los precios se muestran sin impuestos."]),
                ("Responsabilidades del negocio", ["Configurar correctamente servicios, precios, horarios y personal, y revisar las citas en su panel.",
                                                   "Informar a sus clientes sobre el tratamiento de datos y contar con base legal para ello.",
                                                   "No usar el servicio para envíos comerciales no solicitados ni para fines ilícitos."]),
                ("Sobre la inteligencia artificial", ["El asistente se presenta como IA. Puede cometer errores: solo ofrece huecos libres y confirma los datos antes de reservar, pero el negocio sigue siendo responsable de su agenda.",
                                                      "El asistente no da consejo médico, legal ni profesional. Ante urgencias indica llamar al número de emergencias."]),
                ("Datos personales", ["Para los datos de los clientes del negocio, actuamos como encargado del tratamiento conforme al art. 28 RGPD; estas condiciones incluyen el contrato de encargo, que podemos firmar también por separado."]),
                ("Responsabilidad", ["En la medida que permita la ley, nuestra responsabilidad total se limita a lo pagado por el negocio en los 12 meses anteriores."]),
                ("Ley aplicable", ["Legislación española."]),
            ],
            "cookies": [
                ("Qué son", ["Pequeños archivos que el navegador guarda para que la web funcione o para medir anuncios."]),
                ("Cookies que usamos", ["Las técnicas no necesitan consentimiento. Las de publicidad solo se activan si pulsa «Aceptar» en el aviso, y puede cambiar de opinión borrando las cookies de este sitio en su navegador."]),
            ],
        }[page]
    if lang == "en":
        return {
            "legal": [
                ("Site owner", [f"{n}, tax ID {tid}, {addr} ({ctry}). Email: {mail}."]),
                ("What CitaFox is", ["CitaFox is software that lets businesses answer their customers and manage appointments with an AI assistant."]),
                ("Responsibility for content", ["Each business is responsible for what it configures in its assistant (services, prices, hours)."]),
                ("Governing law", ["Spanish law, without prejudice to mandatory consumer protection rules where you live."]),
            ],
            "privacy": [
                ("Who handles your data", [f"Controller: {n}, tax ID {tid}, {addr}. Contact: {mail}."]
                 + ([f"EU representative (Art. 27 GDPR): {c['eu_rep']}."] if c.get("eu_rep") else []) + [
                                           "If you are a customer of a business that uses CitaFox (for example, you book at a salon), that business controls your data and we process it on its behalf."]),
                ("What we collect", ["Businesses: account name and email, business details, billing details.",
                                     "Customers of businesses: name, phone number, booked service and short reason, language, and the conversation with the assistant.",
                                     "Website visitors: technical data and, only with consent, which ad brought you here."]),
                ("Why we use it", ["To provide the service, send necessary account emails, bill and meet legal obligations, and, only with your consent, measure ads.",
                                   "The assistant only asks for what is needed to book. It never asks for medical history or payment card details."]),
                ("How long we keep it", ["Assistant conversations are held in memory only and deleted within a few hours. Bookings and accounts are kept for the life of the contract and then as required by law."]),
                ("Who we share it with", ["We do not sell or share personal information for cross-context behavioral advertising. We use these service providers to run CitaFox:"]),
                ("International transfers", ["Some providers are in the United States. Transfers from the EU rely on the EU-US Data Privacy Framework or the European Commission's standard contractual clauses."]),
                ("Your rights", [f"Depending on where you live (GDPR in the EU, CCPA/CPRA in California and similar US state laws), you can ask to access, correct, delete or port your data, and to opt out. Write to {mail}. We will not discriminate against you for exercising these rights.",
                                 "EU residents may also complain to their data protection authority."]),
            ],
            "terms": [
                ("The service", ["CitaFox provides an AI assistant that answers a business's customers by chat, messaging and phone, and books appointments into its calendar."]),
                ("Trial and subscription", ["The first 14 days are free, no card required. After that the service is billed monthly according to your plan. Each plan includes a number of conversations (and, where applicable, call minutes) per month, shown on the pricing page; usage above it is added to your next invoice at the rate published there, and we email you at 80% and 100%. You can cancel anytime; cancellation takes effect at the end of the paid period. Prices exclude taxes."]),
                ("Your responsibilities", ["Configure your services, prices, hours and staff correctly and review bookings in your dashboard.",
                                           "Inform your customers about data processing and comply with applicable laws, including telemarketing and messaging rules (such as the TCPA in the US).",
                                           "Do not use the service for unsolicited marketing or unlawful purposes."]),
                ("About AI", ["The assistant introduces itself as AI and can make mistakes. It only offers free slots and confirms details before booking, but you remain responsible for your schedule.",
                              "It does not give medical, legal or professional advice and directs emergencies to the local emergency number."]),
                ("Liability", ["To the extent permitted by law, our total liability is limited to the amount you paid in the previous 12 months."]),
                ("Governing law", ["Spanish law, unless mandatory law where you are located says otherwise."]),
            ],
            "cookies": [
                ("What cookies are", ["Small files your browser stores so the site works or to measure ads."]),
                ("Cookies we use", ["Strictly necessary cookies don't need consent. Advertising cookies are set only if you click “Accept” in the banner; you can change your mind by clearing this site's cookies."]),
            ],
        }[page]
    return {
        "legal": [
            ("Владелец сайта", [f"{n}, налоговый номер {tid}, адрес: {addr} ({ctry}). Email: {mail}."]),
            ("Что такое CitaFox", ["Программный сервис, с помощью которого бизнес отвечает клиентам и ведёт запись через ИИ-ассистента."]),
            ("Ответственность за содержание", ["Каждый бизнес сам отвечает за то, что настроил в своём ассистенте: услуги, цены, график."]),
            ("Применимое право", ["Право Испании."]),
        ],
        "privacy": [
            ("Кто обрабатывает данные", [f"Ответственный (контролёр): {n}, налоговый номер {tid}, {addr}. Контакт: {mail}."]
             + ([f"Представитель в ЕС (ст. 27 GDPR): {c['eu_rep']}."] if c.get("eu_rep") else []) + [
                                         "Если вы клиент бизнеса, который пользуется CitaFox (например, записываетесь в салон), за ваши данные отвечает этот бизнес, а мы обрабатываем их по его поручению (ст. 28 GDPR)."]),
            ("Какие данные", ["Бизнесы: имя и email аккаунта, данные бизнеса, платёжные данные.",
                              "Клиенты бизнесов: имя, телефон, услуга и краткий повод записи, язык и переписка с ассистентом.",
                              "Посетители сайта: технические данные и, только с вашего согласия, рекламный источник визита."]),
            ("Зачем и на каком основании", ["Оказание услуги по договору, служебные письма (подтверждение, восстановление пароля), выставление счетов и выполнение закона; измерение рекламы — только с согласия, которое можно отозвать.",
                                            "Ассистент спрашивает только то, что нужно для записи, и никогда не просит медицинские данные или данные карт."]),
            ("Сколько храним", ["Переписка с ассистентом хранится только в памяти и удаляется не позже чем через несколько часов. Записи и аккаунты — пока действует договор, затем столько, сколько требует закон."]),
            ("Кому передаём", ["Мы не продаём данные. Для работы сервиса используем таких поставщиков:"]),
            ("Передача за пределы ЕС", ["Часть поставщиков находится в США. Передача основана на рамочном соглашении ЕС–США о защите данных или на стандартных договорных условиях Еврокомиссии."]),
            ("Ваши права", [f"Вы можете запросить доступ, исправление, удаление, ограничение, перенос данных и возразить против обработки, написав на {mail}. Жалобу можно подать в надзорный орган, в Испании это AEPD (www.aepd.es)."]),
        ],
        "terms": [
            ("Сервис", ["CitaFox — ИИ-ассистент, который отвечает клиентам бизнеса в чате, мессенджерах и по телефону и записывает их в расписание."]),
            ("Пробный период и подписка", ["Первые 14 дней бесплатно, без карты. Затем — ежемесячная подписка по выбранному тарифу. В каждый тариф входит указанное на странице цен число разговоров (и, где есть, минут звонков) в месяц; использование сверх него добавляется к следующему счёту по опубликованной там цене, а при 80% и 100% мы предупреждаем по email. Отменить можно в любой момент, отмена действует с конца оплаченного периода. Цены указаны без налогов."]),
            ("Обязанности бизнеса", ["Правильно настроить услуги, цены, график и сотрудников и проверять записи в кабинете.",
                                     "Сообщать клиентам об обработке их данных и иметь для неё законное основание.",
                                     "Не использовать сервис для спама и незаконных целей."]),
            ("Об искусственном интеллекте", ["Ассистент честно представляется ИИ и может ошибаться: он предлагает только свободное время и подтверждает детали перед записью, но за расписание отвечает бизнес.",
                                             "Ассистент не даёт медицинских, юридических и профессиональных советов и при экстренных случаях направляет к экстренным службам."]),
            ("Ответственность", ["В пределах, допустимых законом, наша ответственность ограничена суммой, оплаченной бизнесом за последние 12 месяцев."]),
            ("Применимое право", ["Право Испании."]),
        ],
        "cookies": [
            ("Что такое cookie", ["Небольшие файлы, которые браузер сохраняет, чтобы сайт работал или чтобы измерять рекламу."]),
            ("Какие cookie мы используем", ["Технические cookie не требуют согласия. Рекламные включаются, только если вы нажали «Принять» в уведомлении; передумать можно, удалив cookie этого сайта в браузере."]),
        ],
    }[page]
