## Resumen

<!-- Qué hace esta historia, en pocas viñetas: endpoints, pantallas, reglas, migraciones. -->

-

## Decisiones

<!-- Decisiones de diseño que tomaste y su razón. Bórrala si no hay. Agrégalas también a docs/decisiones.md. -->

-

## Verificación

Backend (en `backend/`):

- [ ] `uv run ruff check .`
- [ ] `uv run ruff format --check .`
- [ ] `uv run mypy src`
- [ ] `uv run pytest -n auto -m "not perf"`: __ pasaron
- [ ] `uv run pytest -m perf`: __ pasaron (en serie)

Frontend (en `frontend/`):

- [ ] `npm run -s lint`
- [ ] `npm run -s typecheck`
- [ ] `npx vitest run`: __ pasaron
- [ ] `npm run -s build`

Otros:

- [ ] Hay pruebas de dominio, de integración de la API y de frontend.
- [ ] Si cambió el esquema: migración de Alembic y `docs/bdarchitecture.md` actualizado.
- [ ] No subí secretos (`.env`, credenciales, claves, `.claude/settings.local.json`).

Closes #
