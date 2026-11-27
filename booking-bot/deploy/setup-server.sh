#!/usr/bin/env bash
# Первичная настройка чистого сервера Ubuntu 22.04/24.04 (запускать от root):
#   curl -fsSL https://raw.githubusercontent.com/<you>/<repo>/<branch>/booking-bot/deploy/setup-server.sh | bash -s -- <git-url> <branch> <domain>
# или скопировать файл на сервер и выполнить:  bash setup-server.sh <git-url> <branch> <domain>
set -euo pipefail

REPO_URL="${1:?Укажите адрес git-репозитория}"
BRANCH="${2:-main}"
DOMAIN="${3:?Укажите домен, например citabot.example.com}"
DIR=/opt/citabot

echo "==> Обновление системы и установка Docker"
apt-get update -y
apt-get install -y ca-certificates curl git ufw unattended-upgrades
if ! command -v docker >/dev/null; then
  curl -fsSL https://get.docker.com | sh
fi
systemctl enable --now docker

echo "==> Файрвол: только SSH, HTTP, HTTPS"
ufw allow OpenSSH
ufw allow 80/tcp
ufw allow 443/tcp
ufw allow 443/udp
ufw --force enable

echo "==> Автоматические обновления безопасности"
dpkg-reconfigure -f noninteractive unattended-upgrades

echo "==> Код"
if [ -d "$DIR/.git" ]; then
  git -C "$DIR" fetch origin "$BRANCH" && git -C "$DIR" checkout "$BRANCH" && git -C "$DIR" pull --ff-only
else
  git clone --branch "$BRANCH" "$REPO_URL" "$DIR"
fi
cd "$DIR/booking-bot"

if [ ! -f .env ]; then
  cp .env.example .env
  # безопасные значения по умолчанию для сервера
  SECRET=$(openssl rand -base64 48 | tr -d '\n/+=')
  sed -i "s|^SECRET_KEY=.*|SECRET_KEY=$SECRET|" .env
  sed -i "s|^PUBLIC_BASE_URL=.*|PUBLIC_BASE_URL=https://$DOMAIN|" .env
  sed -i "s|^INSECURE_COOKIES=.*|INSECURE_COOKIES=|" .env
  sed -i "s|^DB_PATH=.*|DB_PATH=/app/data/citabot.sqlite3|" .env
  chmod 600 .env
  echo "!!! Создан booking-bot/.env — впишите ключи (ANTHROPIC_API_KEY, SMTP_*, OPERATOR_EMAILS...)"
fi
echo "DOMAIN=$DOMAIN" > deploy/.env

echo "==> Ежедневный бэкап базы в 03:17 (хранится 14 копий)"
cat > /etc/cron.d/citabot-backup <<CRON
17 3 * * * root cd $DIR/booking-bot/deploy && docker compose exec -T app python -m app.backup >> /var/log/citabot-backup.log 2>&1
CRON

echo
echo "Готово. Дальше:"
echo "  1) nano $DIR/booking-bot/.env        — впишите ключи"
echo "  2) cd $DIR/booking-bot/deploy && docker compose up -d --build"
echo "  3) docker compose exec app python -m app.selfcheck --send-test-email you@example.com"
