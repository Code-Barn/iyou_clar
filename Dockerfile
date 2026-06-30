# Stage 1: Build & Dependency Alignment
FROM python:3.13-slim AS builder

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_INSTALL_DIR=/app/.uv-python \
    PYTHONUNBUFFERED=1

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    libpq-dev \
    && rm -rf /var/lib/apt/lists/*

COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev

COPY . .
ENV DJANGO_SETTINGS_MODULE=config.settings
RUN OIDC_RP_CLIENT_ID=builder OIDC_RP_CLIENT_SECRET=builder \
    OIDC_RP_CALLBACK_URL=builder OIDC_OP_JWKS_ENDPOINT=builder \
    SECRET_KEY=compile-time-placeholder \
    uv run python manage.py collectstatic --noinput

RUN uv sync --frozen --no-dev

# Stage 2: Hardened Runtime Execution Environment
FROM python:3.13-slim

RUN useradd -u 10001 -m appuser

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    libpq5 \
    && rm -rf /var/lib/apt/lists/*

COPY --chown=appuser:appuser . .

COPY --chown=appuser:appuser --from=builder /app/.venv /app/.venv
COPY --chown=appuser:appuser --from=builder /app/.uv-python /app/.uv-python

ENV PATH="/app/.venv/bin:$PATH" \
    DJANGO_SETTINGS_MODULE=config.settings \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

COPY --chown=appuser:appuser --from=builder /app/staticfiles /app/staticfiles

COPY --chown=appuser:appuser docker-entrypoint.sh /
RUN chmod +x /docker-entrypoint.sh

USER appuser
ENTRYPOINT ["/docker-entrypoint.sh"]
