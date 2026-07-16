ARG PYTHON_VERSION=3.12

# ---- deps stage ----
FROM python:${PYTHON_VERSION}-slim-bookworm AS builder

COPY --from=ghcr.io/astral-sh/uv:0.4.18 /uv /usr/local/bin/uv

RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    libpq-dev \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

ENV UV_PROJECT_ENVIRONMENT=/venv

COPY pyproject.toml uv.lock ./

RUN uv sync --frozen --no-dev --no-cache --compile-bytecode

COPY . .

# ---- static stage ----
FROM builder AS static

ENV DJANGO_SETTINGS_MODULE=config.settings.production \
    SECRET_KEY=static-collection-only

RUN /venv/bin/python manage.py collectstatic --noinput --clear

# ---- runtime stage ----
FROM python:${PYTHON_VERSION}-slim-bookworm

RUN apt-get update && apt-get install -y --no-install-recommends \
    libpq5 \
    curl \
    && rm -rf /var/lib/apt/lists/*

RUN groupadd --gid 1001 django \
    && useradd --uid 1001 --gid django --no-create-home django

WORKDIR /app

COPY --from=builder --chown=django:django /venv /venv
COPY --from=builder --chown=django:django /app ./
COPY --from=static  --chown=django:django /app/staticfiles ./staticfiles

ENV PATH="/venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

COPY --chown=django:django build.sh ./
RUN chmod +x build.sh

USER django

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=10s --start-period=30s --retries=3 \
    CMD curl -f http://localhost:8000/health/ || exit 1

CMD ["./build.sh"]