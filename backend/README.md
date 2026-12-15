# StaySync · Backend

API de StaySync con FastAPI, SQLAlchemy (async) y PostgreSQL 16. Sigue arquitectura limpia:
`domain` → `application` → `infrastructure` → `api` (más `cli` para los comandos de consola).

## Levantar el proyecto

Desde la raíz del repositorio:

```bash
docker compose up --build
```

Esto inicia PostgreSQL (`db`, puerto 5432), aplica las migraciones (`staysync-migrate`) y sirve la API en
<http://localhost:8000> (documentación OpenAPI en <http://localhost:8000/api/docs>, esquema en `/api/openapi.json`). Las variables de configuración tienen el prefijo
`STAYSYNC_`; copia `backend/.env.example` a `backend/.env` para cambiarlas:

| Variable | Valor por defecto | Descripción |
| --- | --- | --- |
| `STAYSYNC_DATABASE_URL` | (obligatoria) | PostgreSQL de la API de los hoteles, con el rol `staysync_app` (driver `postgresql+asyncpg`) |
| `STAYSYNC_PLATFORM_DATABASE_URL` | — | PostgreSQL del panel de StaySync y sus comandos, con el rol `staysync_platform` |
| `STAYSYNC_MIGRATIONS_DATABASE_URL` | — | PostgreSQL con el rol **dueño** del esquema; solo lo usan las migraciones y `staysync-seed-dev` |
| `STAYSYNC_APP_DB_PASSWORD` | — | Contraseña que `staysync-migrate` asigna a `staysync_app` |
| `STAYSYNC_PLATFORM_DB_PASSWORD` | — | Contraseña que `staysync-migrate` asigna a `staysync_platform` |
| `STAYSYNC_SESSION_IDLE_TIMEOUT_MINUTES` | `30` | Minutos de inactividad antes de que expire la sesión |
| `STAYSYNC_SESSION_MAX_LIFETIME_HOURS` | `12` | Duración máxima de una sesión |
| `STAYSYNC_HOTEL_TOKEN_SECRET` | — | (opcional, historias futuras) Secreto que firma los tokens del panel de los hoteles |
| `STAYSYNC_PLATFORM_TOKEN_SECRET` | — | (opcional) Secreto de los tokens del panel de StaySync |
| `STAYSYNC_SUPPORT_TOKEN_SECRET` | — | (opcional) Secreto de los tokens de acceso de soporte |
| `STAYSYNC_RESEND_API_KEY` / `STAYSYNC_EMAIL_FROM` | — | (opcional) Clave de Resend y remitente de los correos |
| `STAYSYNC_VAPID_PUBLIC_KEY` / `STAYSYNC_VAPID_PRIVATE_KEY` / `STAYSYNC_VAPID_SUBJECT` | — | (opcional) Claves VAPID de las notificaciones push |
| `STAYSYNC_STORAGE_BACKEND` | `local` | Almacenamiento de archivos: `local` o `s3` |
| `STAYSYNC_STORAGE_LOCAL_PATH` | — | (opcional) Carpeta del almacenamiento local |
| `STAYSYNC_S3_BUCKET` / `STAYSYNC_S3_ENDPOINT_URL` | — | (opcional) Bucket y endpoint del almacenamiento S3 |
| `STAYSYNC_PUBLIC_APP_URL` | — | (opcional) URL pública de la aplicación web (enlaces en correos) |

## API

La API de los hoteles vive bajo `/api/...` y la del panel de StaySync vivirá bajo `/api/plataforma/...`.
`GET /api/health` responde `{"status": "ok", "version": "...", "database": "ok"}`; si la base de datos no
contesta `SELECT 1`, responde 503 con `{"status": "degraded", "database": "error", ...}`.

### Formato de errores

Toda respuesta de error es JSON `{"code": str, "message": str, "details": object | null}`; los mensajes
están en español. El `code` es estable (el frontend se basa en él) y `details` solo se llena en 404 de
recursos (`{"resource": ...}`) y en 422 (`{campo: [mensajes]}`). Los 401 incluyen `WWW-Authenticate: Bearer`.
`/api/health` conserva su propio cuerpo.

| Estado | `code` | Cuándo |
| --- | --- | --- |
| 401 | `invalid_credentials` | Correo o contraseña incorrectos en el login |
| 401 | `unauthenticated` | Sin token, token desconocido, sesión expirada o revocada |
| 403 | `forbidden` | El rol del usuario no incluye el módulo |
| 404 | `not_found` | El recurso no existe **o pertenece a otro hotel**; ruta inexistente |
| 405 | `method_not_allowed` | Método HTTP no permitido en la ruta |
| 409 | `conflict` | Correo o identificador de hotel ya existentes |
| 422 | `validation_error` | Datos inválidos (`details` con los campos) o referencia a un registro inexistente/de otro hotel |
| 500 | `internal_error` | Error inesperado; mensaje genérico, sin detalles internos (se registran en el log) |
| otros | `http_error` | Otro error HTTP sin código propio |

## Calidad de código

```bash
cd backend
uv run ruff check && uv run ruff format --check   # lint y formato
uv run mypy src                                   # tipos (estricto)
```

## Base de datos multi-tenant

El esquema (30 tablas, 18 enums, 2 vistas, 6 funciones) está descrito en `docs/bdarchitecture.md` y lo crea
la migración `0001_initial_schema`. Los modelos SQLAlchemy están en
`src/backend/infrastructure/database/models/` (un módulo por área).

- **Tres roles de PostgreSQL.** El dueño del esquema (`staysync`) solo migra. La API de los hoteles se
  conecta como `staysync_app` y el panel de StaySync como `staysync_platform`; ninguno es dueño de nada ni
  superusuario, y `staysync_app` no tiene ningún permiso sobre las tablas `platform_*`. La API mantiene dos
  pools de conexiones, uno por rol (`get_session_factory` y `get_platform_session_factory`).
- **Contraseñas.** La migración crea los roles sin contraseña (`NOLOGIN`). `staysync-migrate` los habilita
  con `STAYSYNC_APP_DB_PASSWORD` y `STAYSYNC_PLATFORM_DB_PASSWORD` después de migrar. Los roles son
  globales del clúster; el usuario que migra necesita `CREATEROLE` (en desarrollo es el superusuario `staysync`).
- **Aislamiento por hotel.** Cada transacción de la API fija el hotel con
  `SELECT set_config('app.hotel_id', '<id>', true)` (`PostgresTenantContext`); las políticas RLS
  (`tenant_isolation`) y las llaves foráneas compuestas hacen el resto. Nunca se filtra por `hotel_id` a mano.
  El login encuentra el hotel con `auth_find_user_by_email()` y la sesión con `auth_find_session()`.
- **Alcance de hotel por petición (`HotelScope`).** Un solo lugar fija `app.hotel_id`: la dependencia
  `get_hotel_scope` (`api/dependencies.py`). Resuelve el hotel del token (`ResolveSessionHotel`, con
  `auth_find_session()`), lo activa con `set_config(..., true)` y solo después se autentica la sesión. Toda
  ruta que toque datos de un hotel depende de ella (a través de `get_authenticated_session`); para
  repositorios de datos del hotel usa `HotelScopedSession`. Un test recorre las rutas y falla si una (salvo
  `/api/health` y `/api/auth/login`) no la usa. El login activa el hotel dentro de `LoginUser`, después de
  encontrarlo por correo. Para las sesiones de soporte, `get_hotel_scope` es el punto de extensión: resolver
  ahí el hotel del token de soporte y activarlo igual.
- **Sin filtros manuales.** Un test estático falla si el código de `infrastructure/database` (salvo
  migraciones, `tenant_context.py` y `dev_seed.py`) filtra por `hotel_id` con `==` o `.where(...)`.
- **Registros de otro hotel: 404, nunca 403.** El RLS oculta la fila, el repositorio devuelve `None` y el
  caso de uso usa `require_found("recurso", registro)` (`application/shared`), que lanza
  `ResourceNotFoundError` (404 `not_found`). Crear un registro que apunta a un ID de otro hotel (por ejemplo
  una sucursal) viola la llave foránea compuesta; el repositorio lo traduce a `InvalidReferenceError`
  (422 `validation_error` con el campo en `details`), sin revelar nada del otro hotel.

```bash
uv run alembic upgrade head    # o staysync-migrate
uv run alembic check           # los modelos y la base no deben diferir
uv run alembic downgrade base
```

## Hoteles, gerentes y datos de desarrollo

Los comandos de alta usan el rol `staysync_platform`:

```bash
docker compose exec backend staysync-create-hotel --name "Hotel Real del Gorrión" --slug real-del-gorrion
docker compose exec backend staysync-create-manager --hotel real-del-gorrion --name "Ana López" --email ana@hotel.mx
```

`staysync-create-hotel` acepta `--timezone` (por defecto `America/Mexico_City`) y llama a `provision_hotel()`,
que también crea las políticas del hotel y los cuatro cargos extra iniciales. `staysync-create-manager` pide
la contraseña (mínimo 8 caracteres); para uso no interactivo define `STAYSYNC_MANAGER_PASSWORD`.

Para cargar datos de desarrollo (dos hoteles, gerente, recepcionista y limpieza en cada uno, y un
`super_admin` de la plataforma; es idempotente y usa el rol dueño):

```bash
docker compose exec backend staysync-seed-dev --yes
```

Imprime las cuentas y la contraseña de desarrollo. Nunca lo ejecutes en producción.

Luego se puede iniciar sesión:

```bash
curl -X POST http://localhost:8000/api/auth/login -H 'Content-Type: application/json' \
  -d '{"email": "recepcion@gorrion.staysync.dev", "password": "StaySync-Dev-2026"}'
curl http://localhost:8000/api/auth/me -H "Authorization: Bearer <access_token>"
curl -X POST http://localhost:8000/api/auth/logout -H "Authorization: Bearer <access_token>"
```

## Ejecutar los tests

Todos (unitarios + integración, con PostgreSQL en Docker; usa la base `staysync_test`):

```bash
docker compose run --rm backend-tests
```

Solo los unitarios, sin base de datos:

```bash
cd backend
uv run pytest tests/unit
```

Los tests de integración vacían todas las tablas, por eso solo se ejecutan contra una base cuyo nombre
termina en `_test`. Las pruebas migran con el rol dueño, asignan las contraseñas de los roles y ejecutan la
aplicación como `staysync_app` (la preparación y la limpieza usan el dueño, que sí puede saltarse el RLS).
Para correrlos fuera de Docker: `docker compose up -d db` y `uv run pytest`; por defecto se conectan a
`localhost:5432/staysync_test` con las contraseñas de desarrollo de `compose.yml`.

> La base `staysync_test` se crea al inicializar el volumen de PostgreSQL por primera vez. Si el volumen
> ya existía, créala con `docker compose exec db createdb -U staysync staysync_test`.

## Migraciones

Las migraciones están en `src/backend/infrastructure/database/migrations`. En Docker se aplican solas al
arrancar. En desarrollo: `uv run staysync-migrate`, o con Alembic directamente
(`uv run alembic upgrade head`, `uv run alembic downgrade base`) usando `alembic.ini`.

> La migración inicial (`0001_initial_schema`) reemplazó a la anterior (solo `users`, `user_sessions` y
> `locations`). Si tu volumen de desarrollo tiene el esquema viejo, recréalo (se pierden solo datos de
> desarrollo): `docker compose down -v && docker compose up --build`.

## Bitácora de auditoría

Cada operación importante deja una entrada (RF-06) en `audit_logs` (hotel) o `platform_audit_logs` (panel de
StaySync). Se escribe con **la misma sesión (transacción) que la operación**: si esta falla y se revierte,
no queda registro. `audit_logs.hotel_id` sale del contexto del hotel (valor por defecto de la columna) y
`staysync_app` solo puede insertar y leer esa tabla, nunca modificarla ni borrarla.

Un caso de uso recibe el autor y la IP de forma explícita (sin FastAPI) y el puerto `AuditLog`
(`PlatformAuditLog` para el panel, con `hotel_id` opcional):

```python
await self._audit_log.record(
    AuditEntry.of_change(
        actor=actor,  # AuditActor.hotel_user(id) | platform_member(id) | system()
        action="update",
        entity_type="user",
        entity_id=user.id,
        old_values=before,  # dicts con el estado antes/después; solo se guardan
        new_values=after,  # los campos que cambiaron (en `create`, todos los nuevos)
        ip_address=ip_address,
    )
)
```

En la API, `RequestContext` (`get_request_context`) arma el autor (usuario autenticado) y la IP
(`get_client_ip`), y `get_audit_log` entrega el `AuditLog` ligado a la transacción de la petición. Los
comandos de consola usan `AuditActor.system()` (o el miembro de StaySync si se conoce).

- **Acciones:** minúsculas con guion bajo: `create`, `update`, `deactivate`, `status_change`,
  `status_rollback`, `support_access`...; en el panel, `hotel_created`, `hotel_suspended`, etc.
  `entity_type` es el tipo de registro (`user`, `reservation`, `hotel`...).
- **Redacción:** nunca se guarda una clave que sea o contenga `password`, `hash`, `token`, `secret` o `totp`
  (sin distinguir mayúsculas), a cualquier nivel de anidación (`compute_change_set`). Los valores se
  convierten a JSON (Decimal y UUID a texto, fechas a ISO 8601, enums a su valor).
