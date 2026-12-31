# AGENTS.md — StaySync

Entrada principal para quien desarrolla en este repositorio y para su agente de IA (Claude Code, Codex, Cursor u otro). `CLAUDE.md` solo importa este archivo.
Lee este documento completo antes de tocar código y sigue los enlaces cuando los necesites.

## Proyecto

StaySync es un SaaS multi-tenant para hoteles: reservaciones, habitaciones y locaciones, estancia (check-in y check-out), pagos y caja, limpieza y mantenimiento. Cada hotel ve solo sus datos (aislamiento por filas en PostgreSQL). El punto de venta (POS) no está en el alcance: no hay historias, tablas ni rutas para él.

## Stack

- **Backend** (`backend/`): Python 3.14, FastAPI, SQLAlchemy 2 asíncrono con asyncpg, Alembic, PostgreSQL 16, FastAPI Users, Pillow y boto3 (fotos), APScheduler (tareas), Resend (correos). Gestor de paquetes: **uv**. Pruebas con pytest, pytest-asyncio, pytest-xdist y httpx; calidad con ruff y mypy estricto.
- **Frontend** (`frontend/`): SPA con TypeScript, React 19, Vite, React Router, TanStack Query, React Hook Form y Zod, Radix UI, lucide-react y CSS Modules con tokens propios (sin Tailwind). Pruebas con Vitest y React Testing Library. Node 24.

## Estructura

```
backend/src/backend/
  domain/          Entidades, reglas, errores y puertos (domain/ports). Sin frameworks.
  application/     Casos de uso: reciben puertos por el constructor. Sin frameworks.
  infrastructure/  SQLAlchemy, migraciones Alembic, tiempo real, correo, almacenamiento, push.
  api/             Routers, esquemas Pydantic, errores HTTP e inyección (api/dependencies.py).
  cli/             Comandos de consola (entry points `staysync-*` de pyproject.toml).
backend/tests/     unit/ (sin base de datos), integration/ (PostgreSQL) y fixtures/role-access.json.
frontend/src/
  app/             Router, layouts, menú y permisos por ruta (route-access.ts).
  features/        Una carpeta por pantalla o módulo (cleaning, room-board, reservations...).
  shared/          Cliente de la API, auth, design-system, tiempo real, formato y utilidades de prueba.
docs/              bdarchitecture.md, guia-implementacion.md y decisiones.md.
docker/            Inicialización de PostgreSQL. `compose.yml` en la raíz.
```

## Documentación

| Documento | Para qué |
| --- | --- |
| [docs/guia-implementacion.md](docs/guia-implementacion.md) | Receta para implementar una historia completa, capa por capa, con los patrones del código. |
| [docs/decisiones.md](docs/decisiones.md) | Decisiones de diseño ya tomadas y puntos de extensión pendientes. Léelo antes de cambiar una regla. |
| [docs/bdarchitecture.md](docs/bdarchitecture.md) | Diccionario de datos: tablas, enums, vistas y restricciones. |
| [backend/README.md](backend/README.md) | Variables de entorno, formato de errores, permisos, multi-tenant, correos, tiempo real, pruebas, migraciones y auditoría. |
| [frontend/README.md](frontend/README.md) | Sistema de diseño, tokens, `PageState`, layouts y permisos del frontend. |
| [README.md](README.md) | Cómo levantar el proyecto. |

## Comandos

Todos se ejecutan desde la carpeta indicada.

```bash
# Raíz
docker compose up --build -d          # web en :3000, API en :8000
docker compose up -d db               # solo la base de datos (basta para desarrollar el backend)

# backend/
uv sync
uv run staysync-migrate               # aplica las migraciones
uv run uvicorn backend.api.main:app --reload
uv run ruff check . && uv run ruff format --check . && uv run mypy src
uv run pytest -n auto -m "not perf"   # suite en paralelo
uv run pytest -m perf                 # pruebas de tiempo, en serie

# frontend/
npm ci
npm run dev                           # :5173, con proxy de /api a :8000
npm run -s lint && npm run -s typecheck && npx vitest run && npm run -s build
```

## Flujo por historia

Una historia es un issue de GitHub (`HU-XX` o `TEC-XX`) dentro de un milestone de fase. El orden importa: revisa sus dependencias antes de empezar.

1. **Lee el issue completo** (`gh issue view N`) y las tablas de `docs/bdarchitecture.md` que toque. Revisa [docs/decisiones.md](docs/decisiones.md) por si ya hay una regla o un punto de extensión para tu historia.
2. **Consulta la documentación actualizada de las librerías** antes de escribir código que las use: en Claude Code, con Context7; en otros agentes, con su herramienta equivalente (MCP de documentación, búsqueda web).
3. **Crea la rama** desde `develop` actualizado: `git checkout develop && git pull && git checkout -b feature/hu-XX-descripcion-corta`.
4. **Implementa** siguiendo [docs/guia-implementacion.md](docs/guia-implementacion.md). Escribe pruebas de dominio, de integración de la API y de frontend.
5. **Checklist de terminado** (todo debe pasar antes del commit):
   - backend, en `backend/`: `uv run ruff check .`, `uv run ruff format --check .`, `uv run mypy src`, `uv run pytest -n auto -m "not perf"` y después `uv run pytest -m perf`;
   - frontend, en `frontend/`: `npm run -s lint`, `npm run -s typecheck`, `npx vitest run` y `npm run -s build`;
   - **no corras pytest y vitest al mismo tiempo**: fallan por falta de CPU;
   - la prueba `perf` de disponibilidad tiene poco margen (300 ms). Si falla solo por tiempo con la máquina cargada, repítela; no subas el límite sin acordarlo.
6. **Un commit por historia.**
7. **Push y PR hacia `develop`**: `gh pr create --base develop`. Usa [la plantilla](.github/pull_request_template.md) y `Closes #N`.
8. **Espera el CI**: `gh pr checks --watch`. El CI corre con cada **push** (no al abrir el PR): el PR muestra los checks del último push de su rama. Hay dos jobs, backend y frontend; el de backend tarda unos 10 a 15 minutos.
9. **Integra con merge commit**: `gh pr merge N --merge`, cuando el PR tenga los checks en verde y la aprobación de otra persona. El admin puede integrar sus propios PRs sin aprobación con `gh pr merge N --merge --admin`. Si el `Closes` no cerró el issue: `gh issue close N --comment "Integrada a develop en el PR #M."`. Al integrar, GitHub borra la rama del PR; en tu equipo: `git checkout develop && git pull --prune && git branch -D <rama>`.

### Ramas principales y promoción

| Rama | Para qué | Cómo se actualiza |
| --- | --- | --- |
| `develop` | Integración | Solo por PR, con los checks `backend` y `frontend` en verde y una aprobación (el admin puede integrar sus propios PRs sin aprobación). Sin push directo, force push ni borrado. |
| `testing` | Pruebas | **Automática**: cuando el CI de `develop` pasa, el workflow `Promoción` la adelanta (fast-forward) a ese commit. Nadie hace push ni PR a `testing`. |
| `main` | Producción | **Manual**: Actions → `Promoción` → *Run workflow*. Adelanta `main` a `testing` después de la aprobación del responsable (environment `production`). Nadie hace push ni PR a `main`. |

Todo el trabajo se integra a `develop`; nunca abras un PR hacia `testing` ni `main`. En GitHub solo existen estas tres ramas: las de trabajo se borran solas al integrar su PR (se pueden restaurar desde el PR). Solo la GitHub App `staysync-promoter` puede escribir en ellas (ruleset del repositorio).

## Ramas, commits y PRs

- **Rama**: `feature/hu-XX-descripcion-corta` (o `feature/tec-XX-...`). Otros prefijos: `chore/` (herramientas y pruebas, p. ej. `chore/pytest-xdist`), `docs/` y `fix/`. Una rama por funcionalidad.
- **Commit**: `feat(alcance-en-español): descripción en español (HU-XX)`, por ejemplo `feat(limpieza): asignar y reasignar tareas de limpieza por locación (HU-25)`. Usa `fix(...)`, `chore(...)`, `ci:` o `docs:` según el caso.
- **Co-autoría**: si usas un agente de IA, la línea `Co-Authored-By` es opcional y queda a tu criterio. No pongas la de otro agente.
- **PR**: título igual al del commit; secciones «Resumen», «Decisiones» (si las hay) y «Verificación» (comandos y conteos de pruebas); `Closes #N`. Las decisiones nuevas también se agregan a [docs/decisiones.md](docs/decisiones.md).

## Entorno local

- `docker compose up --build -d` levanta todo. Solo toca contenedores `staysync-*`.
- **Seed de desarrollo**: `docker compose exec backend staysync-seed-dev --yes`. Es idempotente y no cambia las contraseñas de las cuentas que ya existen. Contraseña: `StaySync-Dev-2026`. Cuentas `gerente@`, `recepcion@` y `limpieza@`, de `gorrion.staysync.dev` y de `demo.staysync.dev`. `admin@staysync.dev` es el super admin del panel de StaySync (`/admin/login`); en su primer acceso le pide configurar el segundo factor.
- **No reinicies la base de desarrollo** (`docker compose down -v`) sin preguntar: borra los datos.
- En el CI, la imagen de PostgreSQL es `mirror.gcr.io/library/postgres:16-alpine` (espejo público de Docker Hub en Google), porque Docker Hub y `public.ecr.aws` cortaban las descargas por límite.

## Reglas de oro de arquitectura

Resumen; el detalle y los fragmentos de código están en [docs/guia-implementacion.md](docs/guia-implementacion.md).

1. **Capas**: `domain` y `application` no importan FastAPI, SQLAlchemy ni Pydantic (lo verifica `tests/unit/test_architecture.py`). Los casos de uso dependen de puertos (`domain/ports`); las implementaciones viven en `infrastructure` y se inyectan en `api/dependencies.py`. SOLID en todo el código.
2. **Idioma**: código, nombres y comentarios en inglés; mensajes al usuario, errores y textos de pantalla en español con acentos.
3. **Permisos**: cada ruta declara su módulo con `require_module(...)`. La matriz de roles es una sola y se comparte con el frontend (`backend/tests/fixtures/role-access.json`).
4. **Multi-tenant**: el hotel sale del token y lo fija la base de datos (RLS). Nunca filtres por `hotel_id` a mano. Un registro de otro hotel o de otra locación responde 404, no 403.
5. **Errores**: 422 por campo (`FieldValidationError`), 409 con código de negocio (`ConflictError`) y mensajes en español.
6. **Concurrencia**: `SELECT ... FOR UPDATE` más un `UPDATE` condicional por estado; `lock_reservation_account` para la cuenta de una reservación.
7. **Auditoría** en la misma transacción que la operación, y **eventos en tiempo real** publicados en esa transacción (se entregan al hacer commit). Los eventos de habitación llevan `location_ids`.
8. **Sin N+1**: las listas cuestan las mismas consultas sin importar cuántos datos haya, y hay una prueba que lo comprueba.
9. **Fechas** de negocio en la zona horaria del hotel (`hotel_settings.timezone`), nunca en la del servidor.
10. **Frontend**: pantallas con `PageState`, tokens del design system, mobile-first y accesibles. Nada de botones que no hacen nada: se deja un espacio preparado (`ROOM_ACTIONS`, `TASK_ACTIONS`...).
11. **Cambios de esquema** solo con migración de Alembic y actualizando `docs/bdarchitecture.md`.

## Seguridad

- Nunca subas secretos: `.env`, `.claude/settings.local.json`, credenciales, claves VAPID ni tokens. Usa `backend/.env.example` y `frontend/.env.example` como referencia.
- Confirma con el responsable antes de cualquier acción destructiva (borrar datos, `git reset --hard`, `git push --force`, `docker compose down -v`) o externa (enviar correos reales, tocar producción).

## Si usas Claude Code

`CLAUDE.md` importa este archivo. Es opcional, pero recomendado en tareas grandes: planear con el modelo más capaz y delegar tareas acotadas a sub-agentes (un modelo más ligero para tareas simples). Para documentación de librerías usa el MCP de Context7. Otros agentes pueden ignorar esta sección.
