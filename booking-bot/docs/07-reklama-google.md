# Реклама в Google: план запуска

## Рекламируют ли такие сервисы
- **Да, и рынок быстро наполняется.** В Испании у конкурентов отдельные страницы под каждую нишу — типичная структура под рекламу и поиск: [SalonBot — peluquerías](https://www.salonbot.es/chatbot-peluqueria), [ConverPilot — peluquerías](https://converpilot.es/peluquerias/), [ClaudIA — peluquerías](https://www.soyclaudia.app/asistente-virtual-ia-peluquerias), [Orbanya](https://orbanya.com/automatizacion-asistentes-ia/asistente-ia-peluquerias/), [Recepio](https://recepio.ai/), [Vexelar](https://vexelar.com/chatbot-whatsapp/).
- **Проверить, кто реально крутит рекламу и с какими текстами**, можно бесплатно в [Google Ads Transparency Center](https://adstransparency.google.com/): введите название конкурента (SalonBot, zChat, Recepio, Gravitas…) и регион «Испания». Сделайте это перед запуском и сохраните их заголовки — от них отталкиваться.
- **Спрос растёт:** по оценке одной компании, запросов «AI receptionist» в 2026 году стало в десятки раз больше ([пресс-релиз](https://www.abnewswire.com/pressreleases/searches-for-ai-receptionist-rose-nearly-70fold-in-a-year-as-small-businesses-turn-to-ai-agents-agents-by-aiq-analysis-finds_844077.html); цифры компании, не независимые).
- **Риск:** по данным маркетинговых сайтов, Google начал встраивать собственного ИИ-администратора в профили компаний для салонов, ресторанов и автосервисов ([источник](https://www.prospectgenius.com/blog/google-is-adding-ai-receptionists-to-business-profiles-is-your-business-ready/)). Наши отличия, на которых держаться в рекламе: запись в реальное расписание, WhatsApp и Telegram, любые языки, кабинет на русском.

**Цены за клик в открытых источниках нет** — их показывает только [Планировщик ключевых слов](https://ads.google.com/home/tools/keyword-planner/) в аккаунте Google Ads (бесплатно, нужен аккаунт). Перед запуском выгрузите оттуда цены по списку ниже для Испании и нужных стран.

## Что уже готово в продукте
| Что | Где |
|---|---|
| 7 рекламных страниц: 5 на испанском под ниши Испании, 2 на русском для бизнеса за границей | `/l/peluquerias`, `/l/barberias`, `/l/clinicas-dentales`, `/l/fisioterapia`, `/l/talleres`, `/l/mastera`, `/l/biznes-za-granicej` |
| Страница без меню, одна кнопка, липкая кнопка на телефоне, ниша уже выбрана в форме регистрации | шаблон `ad_landing.html`, тексты в `app/ad_landings.py` |
| Запоминание источника: utm-метки и `gclid` на 90 дней → записываются в бизнес при регистрации | видно в панели оператора, поиск по `utm_campaign` |
| Тег Google Ads и конверсия «Регистрация» | переменные `GOOGLE_ADS_ID`, `GOOGLE_ADS_CONVERSION_LABEL` |
| Плашка согласия на рекламные cookie (Consent Mode v2): без «Принять» скрипт Google не грузится | `_tracking.html` |

Новая ниша = новая запись в `LANDINGS` в `app/ad_landings.py`.

## Настройка Google Ads (один раз)
1. Создайте аккаунт Google Ads, валюта EUR.
2. Цели → Конверсии → «Сайт» → вручную → действие «Регистрация» (Sign-up), категория «Регистрация», ценность — например €10 (поправите, когда узнаете долю платящих).
3. Скопируйте ID тега (`AW-…`) и метку конверсии → в `.env`: `GOOGLE_ADS_ID=AW-…`, `GOOGLE_ADS_CONVERSION_LABEL=…` → `docker compose up -d`.
4. В настройках аккаунта включите автоматическую пометку (auto-tagging) — тогда в ссылках будет `gclid`.
5. Проверка: откройте `/l/peluquerias`, нажмите «Aceptar», зарегистрируйтесь тестовым email → через несколько часов конверсия появится в Google Ads.

> До запуска рекламы сделайте страницы «Политика конфиденциальности» и «Aviso legal» (сейчас в подвале просто текст). Google требует их для страниц, где собирают личные данные, а закон ЕС — всегда.

## Структура кампаний
Тип: **Поиск** (не Performance Max и не КМС на старте). Одна кампания = страна + язык, одна группа объявлений = одна ниша = один лендинг.

### Кампания 1. Испания, испанский
| Группа | Лендинг | Ключевые слова (фразовое и точное соответствие) |
|---|---|---|
| Peluquerías / estética | `/l/peluquerias?utm_source=google&utm_campaign=es-peluquerias` | "chatbot peluquería", "whatsapp citas peluquería", "programa citas peluquería", "reservas online peluquería", "asistente virtual peluquería", "citas automáticas centro estética" |
| Barberías | `/l/barberias?utm_source=google&utm_campaign=es-barberias` | "app citas barbería", "reservas barbería whatsapp", "bot barbería", "programa citas barbería" |
| Clínicas dentales | `/l/clinicas-dentales?utm_source=google&utm_campaign=es-dental` | "recepcionista virtual clínica dental", "atención telefónica clínica dental", "whatsapp clínica dental citas", "software citas dentista" |
| Fisioterapia | `/l/fisioterapia?utm_source=google&utm_campaign=es-fisio` | "citas online fisioterapia", "programa citas fisioterapeuta", "whatsapp fisioterapia citas" |
| Talleres | `/l/talleres?utm_source=google&utm_campaign=es-talleres` | "citas online taller mecánico", "programa citas taller", "whatsapp taller citas" |

### Кампания 2. Русскоязычные за рубежом
Таргетинг: Испания, Кипр, Португалия, Черногория, Сербия, Грузия, Израиль, Германия, ОАЭ; язык — русский.
| Группа | Лендинг | Ключевые слова |
|---|---|---|
| Мастера | `/l/mastera?utm_source=google&utm_campaign=ru-mastera` | "бот для записи клиентов", "онлайн запись для мастера маникюра", "бот записи whatsapp", "ии администратор для салона" |
| Бизнес за границей | `/l/biznes-za-granicej?utm_source=google&utm_campaign=ru-biznes` | "чат бот для записи клиентов", "ии администратор", "автоматическая запись клиентов", "бот для бизнеса whatsapp" |

### Минус-слова (обязательно)
«Recepcionista» в Испании — это прежде всего **поиск работы**. Без минус-слов бюджет уйдёт на соискателей.
- **ES:** trabajo, empleo, oferta, ofertas, sueldo, salario, curso, cursos, formación, prácticas, plantilla, gratis descargar, cv, currículum, convenio, infojobs, indeed, que es, wikipedia.
- **RU:** вакансия, вакансии, работа, зарплата, обучение, курсы, скачать, бесплатно скачать, своими руками, что такое, резюме.

Каждую неделю смотрите отчёт «Поисковые запросы» и добавляйте в минус всё нецелевое.

## Тексты объявлений (адаптивные)
Заголовки ≤ 30 символов, описания ≤ 90 — проверено.

**ES — заголовки:** Recepcionista IA 24/7 · Citas por WhatsApp 24/7 · Bot de citas para salones · Bot de citas para barberías · Recepcionista IA para clínicas · Prueba gratis 14 días · Sin tarjeta. Listo en 10 min · Responde en cualquier idioma · Aviso de cada cita al móvil · Agenda llena sin contestar

**ES — описания:**
- Contesta a tus clientes por WhatsApp y web y reserva en tu agenda real. Pruébalo gratis.
- Responde en el idioma del cliente: español, inglés, ruso, alemán. 14 días gratis.
- Reserva, cambia y anula citas 24/7. Recibes el aviso de cada cita nueva en Telegram.

**RU — заголовки:** ИИ-администратор 24/7 · Запись клиентов в WhatsApp · Бот отвечает на любом языке · 14 дней бесплатно · Для мастеров за границей · Для бизнеса за границей · Запуск за 10 минут · Кабинет на русском языке · Записи, пока вы спите

**RU — описания:**
- Бот отвечает клиентам на их языке и записывает в свободное время. 14 дней бесплатно.
- Бот говорит с клиентами на испанском, английском, греческом, а с вами — по-русски.
- Чат на сайте, Telegram и WhatsApp. Уведомление о каждой записи вам в Telegram. Без карты.

Заголовок с названием ниши закрепите на позиции 1 в каждой группе (в группе «Barberías» — «Bot de citas para barberías»).

## Бюджет и ставки на старте
- 2 кампании, по **€10–15 в день** каждая, 3–4 недели — этого хватит, чтобы увидеть первые цифры. Точнее — после Планировщика ключевых слов.
- Стратегия: первые 2 недели «Максимум кликов» с ограничением цены клика (по данным Планировщика), после 15–30 регистраций — «Максимум конверсий».
- Расписание: будни 8:00–22:00 по местному времени — владельцы ищут такое вечером после работы и в перерыв.

## Что считать (раз в неделю)
| Метрика | Где |
|---|---|
| Клики, цена клика, CTR | Google Ads |
| Регистрации и цена регистрации по кампании | Google Ads (конверсии) + `/ops` (поиск по `utm_campaign`) |
| Сколько из них подтвердили email, настроили бота, получили первую запись | `/ops` → бизнес |
| Сколько стали платить и через сколько дней | `/ops`, Stripe |

Главная цифра — **стоимость платящего клиента**. Ориентир: она должна окупаться за 3–4 месяца подписки. Если регистрации дешёвые, а платящих нет — проблема не в рекламе, а в активации (бот не настроен, не подключён канал): тогда звоните первым зарегистрированным и смотрите, где они застряли.

## Следующие шаги
- Передавать в Google Ads не только регистрацию, но и **первую оплату** (офлайн-конверсия по `gclid` из `source`) — тогда Google будет искать платящих, а не просто регистрирующихся.
- Ретаргетинг на тех, кто был на лендинге и не зарегистрировался (только с согласием на cookie).
- A/B-тест заголовков лендинга: вторая версия H1 в `LANDINGS`.
