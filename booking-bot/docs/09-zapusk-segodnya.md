# Запуск сегодня на своём сервере (~1 час)

Нужно: сервер, домен (или временный адрес, см. ниже), ключ Claude. Всё остальное — в процессе.

## 1. Сервер (10 минут)
- Любой VPS в ЕС: **Ubuntu 24.04, 2 ядра, 4 ГБ RAM** (Hetzner, OVHcloud, DigitalOcean, Contabo…). Добавьте свой SSH-ключ при создании. Запишите IP.

## 2. Адрес сайта (5 минут)
- **Свой домен:** у регистратора — DNS-запись **A** на IP сервера. Обычно начинает работать за 5–30 минут.
- **Пока домена нет:** временный адрес `ВАШ-IP.sslip.io` (например, `203.0.113.10.sslip.io`) — он сам указывает на ваш IP, https тоже выдаётся. Позже просто поменяете домен.

## 3. Ключ Claude (10 минут)
console.anthropic.com → Billing (пополнить) → API Keys → Create Key → скопировать `sk-ant-…`.

## 4. Установка (15 минут)
На сервере (`ssh root@IP`):
```bash
# доступ сервера к приватному репозиторию — ключ «только чтение»
ssh-keygen -t ed25519 -N "" -f ~/.ssh/id_ed25519 && cat ~/.ssh/id_ed25519.pub
```
Скопируйте вывод → GitHub → репозиторий `dn-generator` → Settings → **Deploy keys** → Add (без права записи). Затем:
```bash
git clone --branch claude/booking-bot-services-erwtpu git@github.com:infernoltc/dn-generator.git /opt/citabot
bash /opt/citabot/booking-bot/deploy/setup-server.sh git@github.com:infernoltc/dn-generator.git claude/booking-bot-services-erwtpu ВАШ-ДОМЕН
nano /opt/citabot/booking-bot/.env
```
В `.env` впишите минимум:
```
ANTHROPIC_API_KEY=sk-ant-…
OPERATOR_EMAILS=ваш@email.com
SKIP_EMAIL_VERIFICATION=1        # тест без почтового сервиса; убрать перед боевым режимом
COMPANY_NAME=…                    # компания, которая продаёт (например, американская LLC)
COMPANY_TAX_ID=…
COMPANY_ADDRESS=…
COMPANY_EMAIL=…
COMPANY_COUNTRY=…
COMPANY_EU_REP=…                  # если продаёт компания не из ЕС: представитель в ЕС
```
Запуск и проверка:
```bash
cd /opt/citabot/booking-bot/deploy && docker compose up -d --build
docker compose exec app python -m app.selfcheck
```
Откройте `https://ВАШ-ДОМЕН/health` → `{"ok":true}`.

## 5. Проверить руками (15 минут)
1. Зарегистрируйтесь с email из `OPERATOR_EMAILS` → появится вкладка «🛠 Оператор».
2. «Настройки бота» → «⚡ Заполнить автоматически» → сайт или фото прайса → «Сохранить».
3. «Проверить бота» → записаться как клиент → запись в «Записях».
4. Telegram: @BotFather → `/newbot` → токен в «Каналы» → написать боту → включить уведомления.

## 6. Телефон (испанский номер уже одобрен) — 10 минут
Работает с номером в **Twilio**.
1. В `.env`: `TWILIO_ACCOUNT_SID=…`, `TWILIO_AUTH_TOKEN=…` → `docker compose up -d`.
2. Twilio Console → Phone Numbers → ваш испанский номер → **Voice → A call comes in:** Webhook `POST https://ВАШ-ДОМЕН/voice/incoming`; **Call status changes:** `POST https://ВАШ-ДОМЕН/voice/status`.
3. Панель «🛠 Оператор» → нужный бизнес → «Номера» → номер в формате `+34…` → Сохранить.
4. Позвоните на номер: меню языков → бот представляется ИИ-ассистентом → запись по голосу.

Голос сейчас — синтез речи Twilio (Amazon Polly / Google), распознавание — Twilio. Для более живого голоса и меньших пауз — следующий шаг: потоковый режим (Twilio ConversationRelay или ElevenLabs).

## 7. Реклама
Готовый файл кампаний — `marketing/google-ads-import.csv` (см. `marketing/README.md`). Импорт в Google Ads Editor за 10 минут, всё на паузе до вашей проверки.
