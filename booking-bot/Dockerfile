FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt

COPY app ./app
COPY data/clinic.example.json ./data/clinic.example.json

# отдельный пользователь без прав root; база и ключи — в томе /app/data
RUN useradd --create-home --uid 10001 citabot && mkdir -p /app/data/backups && chown -R citabot /app/data
USER citabot

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD python -c "import os,urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:%s/health' % os.environ.get('PORT','8000'), timeout=4).status == 200 else 1)"

# Ровно один процесс: сессии диалогов и лимиты хранятся в памяти.
# Порт: $PORT от хостинга (Railway, Render и т.п.), иначе 8000.
CMD ["sh", "-c", "exec uvicorn app.server:build_default_app --factory --host 0.0.0.0 --port ${PORT:-8000} --workers 1 --proxy-headers --forwarded-allow-ips '*'"]
