# syntax=docker/dockerfile:1

# ---------- Stage 1: builder (uv + Python 3.14) ----------
FROM ghcr.io/astral-sh/uv:python3.14-trixie-slim AS builder

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_NO_DEV=1 \
    UV_PYTHON_DOWNLOADS=0

WORKDIR /app

# Dependencias primero: esta capa solo se reconstruye si cambian pyproject.toml o uv.lock
RUN --mount=type=cache,target=/root/.cache/uv \
    --mount=type=bind,source=uv.lock,target=uv.lock \
    --mount=type=bind,source=pyproject.toml,target=pyproject.toml \
    uv sync --locked --no-install-project

# Código fuente: instala el proyecto dentro del .venv (no editable, no necesita /app/src en runtime)
COPY pyproject.toml uv.lock README.md ./
COPY src ./src
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --no-editable

# ---------- Stage test: dependencias de desarrollo + pytest (no forma parte de la imagen final) ----------
FROM builder AS test

ENV UV_NO_DEV=0

RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked

COPY tests ./tests

ENV PATH="/app/.venv/bin:$PATH"
CMD ["pytest"]

# ---------- Stage 2: runtime (sin uv, sin herramientas de build) ----------
FROM python:3.14-slim-trixie AS runtime

RUN groupadd --system --gid 999 app \
    && useradd --system --gid 999 --uid 999 --no-create-home app

ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    STAYSYNC_STORAGE_LOCAL_PATH=/var/lib/staysync/storage

# Folder of the private photos (local storage). Created owned by `app` so a volume mounted here starts
# writable. pillow-heif needs nothing else: its wheel bundles libheif.
RUN mkdir -p /var/lib/staysync/storage && chown app:app /var/lib/staysync/storage

WORKDIR /app
COPY --from=builder --chown=app:app /app/.venv /app/.venv

USER app
EXPOSE 8000

CMD ["uvicorn", "backend.api.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--timeout-graceful-shutdown", "10"]
