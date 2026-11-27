#!/usr/bin/env bash
# Обновление на сервере: бэкап → свежий код → пересборка → проверка.
set -euo pipefail
cd "$(dirname "$0")"
echo "==> Бэкап перед обновлением"
docker compose exec -T app python -m app.backup || echo "(бэкап пропущен: контейнер не запущен)"
echo "==> Код"
git -C .. pull --ff-only
echo "==> Сборка и перезапуск"
docker compose up -d --build
sleep 5
docker compose ps
curl -fsS "https://$(grep ^DOMAIN= .env | cut -d= -f2)/health" && echo " ← сайт отвечает"
