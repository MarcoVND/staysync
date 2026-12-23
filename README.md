# StaySync

SaaS multi-tenant para hoteles: reservaciones, habitaciones y locaciones, estancia (check-in y check-out), pagos y caja, limpieza y mantenimiento.

## Estructura

```
backend/    API con FastAPI, SQLAlchemy y PostgreSQL 16 (arquitectura limpia: domain, application, infrastructure, api)
frontend/   SPA con Vite, React, TypeScript, React Router, TanStack Query, React Hook Form y Zod
docker/     Inicialización de PostgreSQL
docs/       Documentación: bdarchitecture.md (base de datos), guia-implementacion.md y decisiones.md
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
uv run pytest -n auto -m "not perf"              # pruebas en paralelo (una base por worker)
uv run pytest -m perf                            # pruebas de tiempo, en serie
uv run pytest                                    # sin paralelo (o: docker compose run --rm backend-tests)
uv run ruff check && uv run ruff format --check  # lint y formato
uv run mypy src                                  # tipos
```

Frontend (Node 24):

```bash
cd frontend
npm ci
npm run dev          # http://localhost:5173, con proxy de /api a http://localhost:8000
npm test             # Vitest (npx vitest run)
npm run lint         # ESLint
npm run typecheck    # tsc
npm run build
```

## Integración continua

`.github/workflows/ci.yml` corre en cada push a `main` y `develop` y en cada pull request, con dos jobs. Backend: ruff (lint y formato), mypy,
`pytest -n auto -m "not perf"` y después `pytest -m perf` en serie, con PostgreSQL 16. Frontend: ESLint, tsc, Vitest y build.

## Contribuir

El trabajo se integra a `develop` por PR, una historia por rama. Cuando el CI de `develop` pasa, el workflow `Promoción` adelanta `testing` sola; `main` (producción) se adelanta a `testing` a mano, con aprobación (ver «Ramas principales y promoción» en [AGENTS.md](AGENTS.md)). Si usas un agente de IA, que lea primero [AGENTS.md](AGENTS.md).

- [AGENTS.md](AGENTS.md): flujo por historia, checklist de terminado, convenciones de ramas, commits y PRs, y reglas del entorno local.
- [docs/guia-implementacion.md](docs/guia-implementacion.md): cómo implementar una historia, capa por capa y con pruebas.
- [docs/decisiones.md](docs/decisiones.md): decisiones de diseño y puntos de extensión pendientes.
- [docs/bdarchitecture.md](docs/bdarchitecture.md): diccionario de datos.
- [backend/README.md](backend/README.md) y [frontend/README.md](frontend/README.md): detalles de cada parte.

Datos de desarrollo (con `docker compose up -d` corriendo): `docker compose exec backend staysync-seed-dev --yes`.
