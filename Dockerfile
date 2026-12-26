FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DRIVE_HOST=0.0.0.0 \
    DRIVE_PORT=8000 \
    DRIVE_ALLOW_REMOTE=1 \
    DRIVE_MAX_WORKERS=24 \
    DRIVE_REQUEST_TIMEOUT=10 \
    DRIVE_POST_RATE_LIMIT=120

WORKDIR /app
COPY drive ./drive
COPY web ./web
COPY main.py ./main.py

RUN useradd --create-home --uid 10001 drive && \
    mkdir -p /data/drive && \
    chown -R drive:drive /app /data/drive

USER drive
EXPOSE 8000
STOPSIGNAL SIGTERM
HEALTHCHECK --interval=30s --timeout=3s --start-period=10s --retries=3 \
  CMD python -c "from urllib.request import urlopen; urlopen('http://127.0.0.1:8000/api/ready', timeout=2).read()" || exit 1
CMD ["python", "main.py"]
