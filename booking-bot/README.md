# CitaBot: ИИ-администратор записи для клиник (Испания)

Бот отвечает пациентам по **телефону**, в **WhatsApp** и в **веб-чате** 24/7 на испанском, каталанском, английском, русском и немецком. Он видит свободные окна в расписании, записывает, отменяет и переносит визиты, а сложные случаи передаёт администратору заявкой на перезвон.

Первая ниша — стоматологии. Для любой другой сферы с записью (салоны, физиотерапия, ветклиники, автосервисы) достаточно поменять `data/clinic.example.json`.

## Документы
| Файл | Что внутри |
|---|---|
| [docs/01-biznes-plan.md](docs/01-biznes-plan.md) | Рынок Испании, клиент, конкуренты, цены, юнит-экономика, каналы продаж, риски |
| [docs/02-yuridicheskiy-chek-list.md](docs/02-yuridicheskiy-chek-list.md) | autónomo, GDPR/LOPDGDD, EU AI Act, звонки и WhatsApp, договор с клиникой |
| [docs/03-scenariy-dialoga.md](docs/03-scenariy-dialoga.md) | Сценарий бота на испанском: запись, страховки, срочные случаи, отмены, примеры |
| [docs/04-intervyu-klinik.md](docs/04-intervyu-klinik.md) | Скрипты выхода на клиники и 21 вопрос для интервью (испанский + русский) |
| [docs/05-plan-zapuska.md](docs/05-plan-zapuska.md) | План на 90 дней, условия пилота, метрики, технический план |
| [landing/index.html](landing/index.html) | Лендинг для клиник на 4 языках (ES · CA · EN · RU) с переключателем; язык можно задать ссылкой `?lang=ca` |

## Как устроено
```
Пациент ── телефон (Twilio) ──┐
        ── WhatsApp (Meta) ───┼─► app/server.py ─► app/agent.py ─► Claude API
        ── веб-чат ───────────┘                        │  инструменты:
                                                       ▼  find_free_slots, create_booking,
                                               app/store.py  find_my_bookings, cancel_booking,
                                               (расписание)  request_callback, end_conversation
Клиника ── /admin (записи и заявки на перезвон)
```
- `app/prompts.py` — системный промпт (правила записи, безопасность, стиль) и описания инструментов.
- `app/agent.py` — цикл «модель → инструменты → модель», сессии в памяти с автоудалением.
- `app/store.py` — расписание на SQLite: окна с учётом часов работы, сиесты, праздников и минимального времени до записи; защита от двойной записи. Для реальной клиники заменяется адаптером к её программе.
- `app/channels/` — телефон (Twilio TwiML) и WhatsApp (Cloud API).

## Быстрый старт (локально, веб-чат)
```bash
cd booking-bot
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env        # впишите ANTHROPIC_API_KEY и ADMIN_PASSWORD
uvicorn app.server:build_default_app --factory --reload --port 8000
```
- Чат пациента: http://localhost:8000
- Панель клиники: http://localhost:8000/admin (логин `admin`, пароль из `ADMIN_PASSWORD`)

Тесты (без ключа и без сети):
```bash
python -m pytest -q
```

## Настройка под клинику
Скопируйте `data/clinic.example.json`, поменяйте название, адрес, часы (включая перерыв), праздники, страховки, услуги с длительностью и ценой, врачей и FAQ. Укажите файл в `CLINIC_CONFIG`.

## Подключение телефона (Twilio)
1. Купите испанский номер в Twilio (для испанских номеров нужен пакет документов с адресом).
2. В настройках номера → *A call comes in* → Webhook `POST https://ВАШ-ДОМЕН/voice/incoming`.
3. *Call status changes* → `POST https://ВАШ-ДОМЕН/voice/status` (удаляет сессию после звонка).
4. В `.env`: `TWILIO_AUTH_TOKEN` (включает проверку подписи) и `PUBLIC_BASE_URL`.
5. Клиника настраивает у своего оператора переадресацию на этот номер: «не ответили / занято / вне рабочего времени».

Звонок: меню языка (1–5), приветствие с раскрытием ИИ, затем диалог. Пока бот думает, пациент слышит «Un momento», поэтому 15-секундный таймаут Twilio не страшен. Для меньшей задержки следующий шаг — потоковый голос (Twilio ConversationRelay / Media Streams).

## Подключение WhatsApp (Meta Cloud API)
1. Создайте приложение в Meta for Developers → продукт WhatsApp → номер.
2. Webhook: `https://ВАШ-ДОМЕН/webhooks/whatsapp`, verify token = `WHATSAPP_VERIFY_TOKEN`, подписка на `messages`.
3. В `.env`: `WHATSAPP_TOKEN`, `WHATSAPP_PHONE_NUMBER_ID`, `WHATSAPP_APP_SECRET` (проверка подписи).

## Деплой
Нужен сервер **в ЕС** с HTTPS (GDPR). Минимально: любая VM во Франкфурте/Париже/Мадриде, `uvicorn` за nginx/Caddy, `.env` с ключами, бэкап `data/bookings.sqlite3`.

## Модель
По умолчанию `claude-opus-5-5` с `effort=low` (живому диалогу глубокие размышления не нужны). Модель и effort меняются в `.env` (`BOT_MODEL`, `BOT_EFFORT`). Если модель откажется отвечать, включён серверный fallback: API сам повторит запрос на запасной модели. Системный промпт и история кэшируются, так что повторные запросы в диалоге дешевле.

## Что дальше
См. «Технический план» в [docs/05-plan-zapuska.md](docs/05-plan-zapuska.md): интеграция с расписанием пилотной клиники, уведомления, напоминания в WhatsApp, потоковый голос, голосовые сообщения, мульти-клиника.
