# StaySync

Aplicación web para hoteles: reservaciones, habitaciones, locaciones y punto de venta (POS).

## Estructura

```
backend/    API con FastAPI, SQLAlchemy y PostgreSQL 16 (arquitectura limpia: domain, application, infrastructure, api)
frontend/   SPA con Vite, React, TypeScript, React Router, TanStack Query, React Hook Form y Zod
docker/     Inicialización de PostgreSQL
docs/       Documentación (esquema de la base de datos en docs/bdarchitecture.md)
```

La API de los hoteles vive bajo `/api/...` y la de la plataforma bajo `/api/plataforma/...`.

## Ejecutar todo

```bash
docker compose up --build
```

| Servicio | URL |
| --- | --- |
| Aplicación web (nginx, proxy de `/api`) | <http://localhost:3000> (cambia el puerto con `STAYSYNC_WEB_PORT`) |
| API | <http://localhost:8000/api/health> |
| Documentación OpenAPI | <http://localhost:8000/api/docs> |
| PostgreSQL | `localhost:5432` |

Variables de entorno: ver `backend/.env.example` (prefijo `STAYSYNC_`) y `frontend/.env.example` (`VITE_API_URL`).
Más detalles del backend en `backend/README.md`.

## Desarrollo

Backend (requiere [uv](https://docs.astral.sh/uv/) y la base de datos: `docker compose up -d db`):

```bash
cd backend
uv sync
uv run staysync-migrate
uv run uvicorn backend.api.main:app --reload     # http://localhost:8000
uv run pytest                                    # pruebas (o: docker compose run --rm backend-tests)
uv run ruff check && uv run ruff format --check  # lint y formato
uv run mypy src                                  # tipos
```

Frontend (Node 24):

```bash
cd frontend
npm ci
npm run dev          # http://localhost:5173, con proxy de /api a http://localhost:8000
npm test             # Vitest
npm run lint         # ESLint
npm run typecheck    # tsc
npm run build
```

## Integración continua

`.github/workflows/ci.yml` corre en cada push y pull request: ruff, mypy y pytest (con PostgreSQL 16) para
el backend; ESLint, tsc, Vitest y build para el frontend.
