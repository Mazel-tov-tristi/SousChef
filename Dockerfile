FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

RUN python -m pip install --no-cache-dir \
        "alembic>=1.18,<2" \
        "fastapi>=0.139,<0.140" \
        "pydantic-settings>=2.14,<3" \
        "psycopg[binary]>=3.3,<4" \
        "sqlalchemy>=2.0.51,<2.1" \
        "uvicorn>=0.52,<0.53" \
    && addgroup --system souschef \
    && adduser --system --ingroup souschef --home /app --no-create-home souschef

COPY --chown=souschef:souschef app/ app/
COPY --chown=souschef:souschef alembic/ alembic/
COPY --chown=souschef:souschef alembic.ini ./alembic.ini
COPY --chown=souschef:souschef docker/entrypoint.sh ./docker/entrypoint.sh

RUN chmod 0555 /app/docker/entrypoint.sh

USER souschef

EXPOSE 8000

HEALTHCHECK --interval=10s --timeout=3s --start-period=10s --retries=5 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/v1/health', timeout=2).read()"]

ENTRYPOINT ["/app/docker/entrypoint.sh"]
CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
