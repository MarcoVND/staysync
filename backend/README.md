# StaySync · Backend

API de StaySync con FastAPI, SQLAlchemy (async) y PostgreSQL 16. Sigue arquitectura limpia:
`domain` → `application` → `infrastructure` → `api` (más `cli` para los comandos de consola).

## Levantar el proyecto

Desde la raíz del repositorio:

```bash
docker compose up --build
```

Esto inicia PostgreSQL (`db`, puerto 5432), aplica las migraciones (`staysync-migrate`) y sirve la API en
<http://localhost:8000> (documentación en `/docs`). Las variables de configuración tienen el prefijo
`STAYSYNC_`; copia `backend/.env.example` a `backend/.env` para cambiarlas:

| Variable | Valor por defecto | Descripción |
| --- | --- | --- |
| `STAYSYNC_DATABASE_URL` | (obligatoria) | URL de PostgreSQL con el driver `postgresql+asyncpg` |
| `STAYSYNC_SESSION_IDLE_TIMEOUT_MINUTES` | `30` | Minutos de inactividad antes de que expire la sesión |
| `STAYSYNC_SESSION_MAX_LIFETIME_HOURS` | `12` | Duración máxima de una sesión |

## Crear el gerente inicial

Mientras no exista la gestión de usuarios, el primer gerente se crea desde la consola:

```bash
docker compose exec backend staysync-create-manager --name "Ana López" --email ana@hotel.mx
```

El comando pide la contraseña (mínimo 8 caracteres). Para uso no interactivo:

```bash
docker compose exec -e STAYSYNC_MANAGER_PASSWORD=Secreta123 backend \
  staysync-create-manager --name "Ana López" --email ana@hotel.mx
```

Luego se puede iniciar sesión:

```bash
curl -X POST http://localhost:8000/auth/login -H 'Content-Type: application/json' \
  -d '{"email": "ana@hotel.mx", "password": "Secreta123"}'
curl http://localhost:8000/auth/me -H "Authorization: Bearer <access_token>"
curl -X POST http://localhost:8000/auth/logout -H "Authorization: Bearer <access_token>"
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
termina en `_test`. Para correrlos fuera de Docker: `docker compose up -d db`, y luego
`STAYSYNC_DATABASE_URL=postgresql+asyncpg://staysync:staysync@localhost:5432/staysync_test uv run pytest`.

> La base `staysync_test` se crea al inicializar el volumen de PostgreSQL por primera vez. Si el volumen
> ya existía, créala con `docker compose exec db createdb -U staysync staysync_test`.

## Migraciones

Las migraciones están en `src/backend/infrastructure/database/migrations`. En Docker se aplican solas al
arrancar. En desarrollo: `uv run staysync-migrate`, o con Alembic directamente
(`uv run alembic upgrade head`, `uv run alembic downgrade base`) usando `alembic.ini`.
