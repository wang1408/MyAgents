FROM python:3.12-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    MEDIGUIDE_REPORT_STORAGE_PATH=/data/private/reports

WORKDIR /app

RUN groupadd --system --gid 10001 mediguide \
    && useradd --system --uid 10001 --gid mediguide --home-dir /app --shell /usr/sbin/nologin mediguide \
    && mkdir -p /data/private/reports \
    && chown -R mediguide:mediguide /data/private

COPY backend/pyproject.toml /app/pyproject.toml
COPY backend/app /app/app
COPY backend/alembic /app/alembic
COPY backend/alembic.ini /app/alembic.ini
COPY backend/scripts /app/scripts
COPY deploy/backend/entrypoint.sh /usr/local/bin/mediguide-entrypoint

RUN python -m pip install --upgrade pip \
    && python -m pip install . \
    && chmod 0555 /usr/local/bin/mediguide-entrypoint \
    && chown -R mediguide:mediguide /data/private \
    && chmod -R a-w /app

USER 10001:10001

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=3).read()"

ENTRYPOINT ["/usr/local/bin/mediguide-entrypoint"]
