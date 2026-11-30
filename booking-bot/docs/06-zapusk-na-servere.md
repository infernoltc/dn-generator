# Запуск на сервере: пошагово

Время: 40–60 минут. Что понадобится купить или завести (это делаете вы, у меня нет доступа к вашим аккаунтам и картам):

| Что | Где | Зачем |
|---|---|---|
| Сервер (VPS) в ЕС, Ubuntu 24.04, 2 vCPU / 4 ГБ RAM | Hetzner, OVHcloud, Scaleway, DigitalOcean (Франкфурт/Амстердам) и т.п. | Здесь работает платформа. Данные клиентов в ЕС — проще с GDPR |
| Домен | Namecheap, Porkbun, Cloudflare, любой регистратор | Адрес сайта, https, ссылки в письмах |
| Ключ Claude API | console.anthropic.com → API Keys (+ пополнить баланс) | Мозги бота |
| Почтовый сервис (SMTP) | Brevo, Postmark, Mailgun, Amazon SES… | Письма: подтверждение email, сброс пароля |
| Stripe (по желанию сразу, можно позже) | stripe.com | Приём оплаты подписок |

Начать можно с сервера, домена и ключа Claude. Почту и Stripe — следом.

---

## Шаг 1. Домен → сервер
1. Создайте сервер (Ubuntu 24.04), добавьте свой SSH-ключ. Запишите его IP.
2. У регистратора домена создайте DNS-запись: **тип A**, имя `@` (или поддомен, например `app`), значение — IP сервера.
3. Подождите 5–30 минут, проверьте: `ping ваш-домен` показывает IP сервера.

## Шаг 2. Доступ сервера к коду (репозиторий приватный)
На сервере:
```bash
ssh root@IP_СЕРВЕРА
ssh-keygen -t ed25519 -N "" -f ~/.ssh/id_ed25519
cat ~/.ssh/id_ed25519.pub
```
Скопируйте ключ → GitHub → репозиторий `dn-generator` → **Settings → Deploy keys → Add deploy key** (только чтение, без «Allow write access»).
Проверка: `ssh -T git@github.com` → «successfully authenticated».

## Шаг 3. Установка одной командой
На сервере (подставьте свой домен):
```bash
curl -fsSL -o setup.sh https://raw.githubusercontent.com/infernoltc/dn-generator/claude/booking-bot-services-erwtpu/booking-bot/deploy/setup-server.sh
# если raw-ссылка недоступна (приватный репозиторий) — скопируйте файл deploy/setup-server.sh на сервер вручную
bash setup.sh git@github.com:infernoltc/dn-generator.git claude/booking-bot-services-erwtpu ваш-домен.com
```
Скрипт: ставит Docker, включает файрвол (только 22/80/443) и автообновления безопасности, скачивает код в `/opt/citabot`, создаёт `.env` с секретным ключом и вашим доменом, настраивает ежедневный бэкап базы.

## Шаг 4. Ключи в `.env`
```bash
nano /opt/citabot/booking-bot/.env
```
Обязательно:
- `ANTHROPIC_API_KEY=` — ключ Claude;
- `COMPANY_NAME`, `COMPANY_TAX_ID`, `COMPANY_ADDRESS`, `COMPANY_EMAIL` — реквизиты для страниц «Правовая информация», «Политика конфиденциальности» и др. (пока не заданы, там видна пометка «черновик»);
- `OPERATOR_EMAILS=` — ваш email (доступ к панели `/ops`);
- `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `MAIL_FROM` — данные SMTP вашего почтового сервиса.

Уже заполнено скриптом: `SECRET_KEY`, `PUBLIC_BASE_URL=https://ваш-домен`. `INSECURE_COOKIES` должен быть **пустым**.

## Шаг 5. Запуск
```bash
cd /opt/citabot/booking-bot/deploy
docker compose up -d --build
docker compose ps            # app должен стать (healthy)
```
Откройте `https://ваш-домен` — сертификат https Caddy получит сам за ~минуту.

## Шаг 6. Самопроверка
```bash
docker compose exec app python -m app.selfcheck --send-test-email ваш@email.com
```
Скрипт делает настоящие запросы: короткий запрос к Claude, вход на SMTP с тестовым письмом, проверку цен Stripe, доступность сайта снаружи. Цель — **0 ошибок**; предупреждения про ещё не подключённые каналы нормальны.

## Шаг 7. Проверка руками (15 минут)
- [ ] Лендинг открывается, переключаются языки RU/EN/ES/CA.
- [ ] «Написать демо-боту» → бот отвечает и записывает на приём.
- [ ] Регистрация с вашим email из `OPERATOR_EMAILS` → пришло письмо (проверьте «Спам») → ссылка подтверждает email.
- [ ] В шапке появилась вкладка «🛠 Оператор», видна сводка.
- [ ] Настройки бота: поменять цену, сохранить. «Проверить бота» → записаться как клиент → запись видна в «Записях».
- [ ] Каналы → Telegram: @BotFather → `/newbot` → вставить токен → написать своему боту → бот отвечает.
- [ ] Включить уведомления по ссылке → сделать запись → уведомление пришло в Telegram.
- [ ] Выйти → «Забыли пароль?» → письмо → новый пароль → вход.
- [ ] Вставить виджет (`<script …>`) на любую тестовую страницу → кнопка чата работает.

## Шаг 8. Stripe (когда будете готовы принимать оплату)
Начните в **тестовом режиме** (ключи `sk_test_…`):
1. Products → создать 3 продукта с ежемесячной ценой: Старт €29, Бизнес €79, Всё включено €199. Скопировать id цен (`price_…`) в `STRIPE_PRICE_BASIC/PRO/VOICE`.
2. Developers → API keys → Secret key → `STRIPE_SECRET_KEY`.
3. Developers → Webhooks → Add endpoint `https://ваш-домен/webhooks/stripe`, события `checkout.session.completed`, `customer.subscription.updated`, `customer.subscription.deleted` → Signing secret → `STRIPE_WEBHOOK_SECRET`.
4. Settings → Billing → Customer portal → включить.
5. `docker compose up -d` (перечитать `.env`) → selfcheck → в кабинете «Тариф» → оплатить тестовой картой `4242 4242 4242 4242` → тариф стал активным.
6. Всё работает → повторить с боевыми ключами (`sk_live_…`).

## Шаг 9. WhatsApp и телефон (по мере появления клиентов)
- **WhatsApp:** Meta for Developers → приложение → WhatsApp → номер. Вебхук `https://ваш-домен/webhooks/whatsapp`, verify token = `WHATSAPP_VERIFY_TOKEN`; в `.env` — `WHATSAPP_TOKEN`, `WHATSAPP_APP_SECRET`. `phone_number_id` номера → панель `/ops` → бизнес → «Номера».
- **Телефон:** Twilio → купить номер в стране клиента → Voice webhook `POST https://ваш-домен/voice/incoming`, Status callback `POST https://ваш-домен/voice/status`; `TWILIO_ACCOUNT_SID` и `TWILIO_AUTH_TOKEN` в `.env`; номер → `/ops` → бизнес.
- **SMS (США и Канада):** у того же номера → Messaging webhook `POST https://ваш-домен/webhooks/sms`. Для США номер должен пройти регистрацию **A2P 10DLC** в Twilio (бренд + кампания «Customer care / appointment booking») — без неё операторы блокируют SMS. Включите Advanced Opt-Out: на STOP/HELP отвечает сам Twilio.

---

## Обслуживание
| Задача | Команда (в `/opt/citabot/booking-bot/deploy`) |
|---|---|
| Обновить до новой версии | `./update.sh` (бэкап → код → пересборка → проверка) |
| Логи | `docker compose logs -f app` |
| Бэкап вручную | `docker compose exec app python -m app.backup` |
| Где бэкапы | в томе, `docker compose exec app ls /app/data/backups` (14 последних) |
| Скопировать бэкап к себе | `docker compose cp app:/app/data/backups ./backups` → `scp` на свой компьютер |
| Перезапуск | `docker compose restart app` |

**Важно:**
- Копируйте бэкапы **за пределы сервера** (хотя бы раз в неделю) или включите снапшоты у хостинга.
- Подключите бесплатный мониторинг доступности (UptimeRobot, Better Stack) на `https://ваш-домен/health`.
- Приложение работает в **одном** процессе (диалоги и лимиты в памяти) — не увеличивайте `--workers`. Одного сервера хватит на сотни бизнесов; при росте — переезд на PostgreSQL и Redis.
- Страницы `/legal`, `/privacy`, `/terms`, `/cookies` (ES/EN/RU) уже есть — это шаблоны: заполните реквизиты и покажите текст юристу до запуска рекламы и приёма платежей.
