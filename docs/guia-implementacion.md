# Guía de implementación de una historia

Receta para implementar una historia completa (backend, frontend y pruebas) con los patrones que ya usa el código. El flujo de trabajo (ramas, commits, PR, CI) está en [AGENTS.md](../AGENTS.md); aquí está el **cómo se programa**.

Los ejemplos salen de historias ya integradas, para que puedas abrir los archivos y copiar la forma:

- **HU-25** (asignar y reasignar tareas de limpieza): `POST /api/limpieza/tareas/{id}/asignar`.
- **HU-27** (iniciar y terminar la limpieza): `POST /api/limpieza/tareas/{id}/iniciar` y `/terminar`.
- **HU-19** (cargos extra): `POST /api/reservaciones/{id}/cargos`.

Antes de empezar, revisa [decisiones.md](decisiones.md): puede haber una regla ya tomada o un punto de extensión para tu historia.

## Orden de trabajo

1. Lee el issue (`gh issue view N`) y las tablas de [bdarchitecture.md](bdarchitecture.md).
2. Domain: reglas, errores y puertos. Pruebas unitarias.
3. Application: el caso de uso. Pruebas unitarias con fakes.
4. Infrastructure: repositorio o lector, y la migración si cambia el esquema.
5. API: esquemas, router, inyección en `api/dependencies.py` y registro en `api/main.py`. Pruebas de integración.
6. Frontend: API del feature, hooks, pantalla, ruta y menú. Pruebas de Vitest.
7. Checklist de terminado de [AGENTS.md](../AGENTS.md#flujo-por-historia).

Las capas de adentro no conocen las de afuera: `domain` y `application` no importan FastAPI, SQLAlchemy ni Pydantic (lo verifica `backend/tests/unit/test_architecture.py`).

## Backend, capa por capa

Todas las rutas son relativas a `backend/src/backend/`.

### Domain: entidades, reglas y errores

Qué va: dataclasses inmutables (`frozen=True, slots=True`) con los datos que las reglas necesitan, funciones `ensure_*` que lanzan el error de negocio, constantes con el código y el mensaje, y los puertos.

Ejemplo (HU-25, `domain/cleaning/assignment.py`):

```python
ASSIGNABLE_STATUSES = (CleaningTaskStatus.PENDING, CleaningTaskStatus.ASSIGNED)
NOT_ASSIGNABLE_CODE = "cleaning_task_not_assignable"
_NOT_ASSIGNABLE_MESSAGES = {
    CleaningTaskStatus.IN_PROGRESS: "La habitación ya se está limpiando, no se puede reasignar la tarea.",
    ...
}

def ensure_task_is_assignable(status: CleaningTaskStatus) -> None:
    """409 unless the task is `pending` or `assigned`."""
    if status in ASSIGNABLE_STATUSES:
        return
    raise ConflictError(NOT_ASSIGNABLE_CODE, _NOT_ASSIGNABLE_MESSAGES[status])

def ensure_assignee_can_clean(assignee: User | None, location_id: int) -> None:
    if assignee is None:
        raise FieldValidationError(ASSIGNEE_FIELD, UNKNOWN_ASSIGNEE_MESSAGE)
    ...
```

Reglas:

- Los errores de negocio son subclases de `DomainError` en `domain/errors.py`; la API los traduce a HTTP en `api/error_handlers.py`. El dominio nunca lanza `HTTPException`.
- Todo error lleva un **código estable** (`snake_case`, el frontend se apoya en él) y un **mensaje en español**.
- Una decisión de negocio no obvia se deja escrita junto a la regla con un comentario `DECISION:` y se agrega a [decisiones.md](decisiones.md).
- Exporta lo público en el `__init__.py` del paquete (por ejemplo `domain/cleaning/__init__.py`).

**Puertos** (`domain/ports/`): clases abstractas (`ABC`) que describen lo que el caso de uso necesita, en términos del negocio. `repositories.py` (repositorios y lectores), `services.py` (reloj, publicador de eventos, push, hash), `audit.py`, `emails.py`, `files.py`, `jobs.py`. Un repositorio escribe; un lector (`*Reader`) arma pantallas con una cantidad fija de consultas. Agrega el puerto nuevo al `__init__.py` de `domain/ports`.

### Application: casos de uso

Un caso de uso es una clase con `__init__` que recibe **solo puertos** y un método `execute(command)`. Los comandos son dataclasses. Lo que debe ocurrir en la transacción va numerado en el docstring.

Ejemplo (HU-25, `application/cleaning/assign_cleaning_task.py`): bloquea la tarea, decide con las reglas del dominio, escribe, notifica, audita y **devuelve los eventos** para que la API los publique:

```python
async def execute(self, command: AssignCleaningTaskCommand) -> AssignedCleaningTask:
    task = require_found("cleaning_task", await self._tasks.lock_for_assignment(command.task_id))
    if is_already_assigned_to(task, command.assignee_id):
        return AssignedCleaningTask(await self._card(task.id), ())
    ensure_task_is_assignable(task.status)
    ensure_assignee_can_clean(await self._users.get_by_id(command.assignee_id), task.location_id)
    await self._tasks.assign(Assignment(task.id, command.assignee_id, command.assigned_by, self._clock.now()))
    ...
    return AssignedCleaningTask(await self._card(task.id), (event,))
```

- Nunca construyas una dependencia dentro del caso de uso: se inyecta (SOLID, y así los tests usan fakes).
- `require_found(recurso, registro)` (`application/shared/require_found.py`) convierte `None` en 404.
- Exporta el caso de uso en el `__init__.py` de su paquete (`application/cleaning/`).

### Infrastructure: repositorios y lectores SQLAlchemy

Implementan los puertos en `infrastructure/database/` (`cleaning_task_repository.py`, `cleaning_task_reader.py`...). Reciben la `AsyncSession` de la petición y **nunca filtran por `hotel_id`**: lo hace RLS (ver [multi-tenant](#aislamiento-multi-tenant-y-rls)). Los modelos están en `infrastructure/database/models/`.

Otras piezas de infraestructura: `realtime/` (publicador y listener), `push/`, `email/`, `storage/`, `images/`, `scheduling/`, `security/`.

### API: routers, esquemas e inyección

- **Esquema** Pydantic en `api/schemas/<area>.py`, con un `from_card(...)` o similar que convierte el modelo de dominio (`api/schemas/cleaning.py`). Los importes viajan como cadenas decimales.
- **Router** en `api/routers/<area>.py`: delgado. Declara el permiso, arma el comando con el usuario y la IP (`RequestContext`), llama al caso de uso, publica los eventos y responde. Regístralo en `api/main.py` (`create_api_router`).
- **Inyección** en `api/dependencies.py`: un `get_<caso_de_uso>` que construye el caso de uso con sus puertos. Los repositorios se construyen sobre `HotelScopedSession`:

```python
def get_cleaning_task_repository(session: HotelScopedSession) -> CleaningTaskRepository:
    return SqlAlchemyCleaningTaskRepository(session)

def get_assign_cleaning_task(
    tasks: Annotated[CleaningTaskRepository, Depends(get_cleaning_task_repository)],
    ...
    audit_log: Annotated[AuditLog, Depends(get_audit_log)],
    clock: Annotated[Clock, Depends(get_clock)],
) -> AssignCleaningTask:
    return AssignCleaningTask(tasks, reader, users, notifications, push, audit_log, clock)
```

Los tests sustituyen cualquiera de estas dependencias con `app.dependency_overrides[dependencies.get_push_notifier] = ...`.

## Patrones que se repiten

### Permisos por rol

Cada ruta declara quién puede llamarla (`api/access_control.py`). Un test recorre todas las rutas y falla si alguna no pública no declara permiso.

```python
router = APIRouter(
    prefix="/limpieza",
    tags=["cleaning"],
    dependencies=[Depends(require_module(Module.FRONT_DESK))],   # gerente y recepción
)
```

- `require_module(Module.X)`: 401 sin sesión, 403 si el rol no tiene el módulo. `require_authenticated_role()` abre la ruta a cualquier rol.
- **Guards de rol** para pantallas que trabajan con lo propio del empleado. `require_housekeeping_staff` deja pasar solo a limpieza, aunque el módulo `housekeeping` también lo tengan el gerente y la recepcionista (`api/routers/housekeeping_tasks.py`):

```python
router = APIRouter(
    prefix="/limpieza",
    dependencies=[Depends(require_module(Module.HOUSEKEEPING)), Depends(require_housekeeping_staff)],
)
```

- **Matriz compartida con el frontend.** Existe `backend/tests/fixtures/role-access.json`. La matriz del backend (`domain/access/role_access.py`, `ROLE_ACCESS`) y la del frontend (`frontend/src/shared/auth/permissions.ts`) se comparan contra ese JSON (`tests/unit/test_access_matrix.py` y `permissions.test.ts`). Si agregas un módulo, cambia las tres cosas. `tests/integration/test_permission_matrix.py` llama a cada endpoint con cada rol.
- Si un catálogo lo leen más roles que quienes lo modifican, la lectura lleva su propio módulo y la escritura pide `configuration` (ver [backend/README.md](../backend/README.md#permisos-por-rol-tec-05)).

### Aislamiento multi-tenant y RLS

El hotel de la sesión **sale del token firmado** (claim `hid`) y lo fija una sola dependencia, `get_hotel_scope` (`api/dependencies.py`), con `set_config('app.hotel_id', ..., true)` dentro de la transacción (`infrastructure/database/tenant_context.py`). Las políticas RLS de PostgreSQL hacen el resto.

- Construye los repositorios sobre `HotelScopedSession`: así queda garantizado que el hotel está fijado antes de la primera consulta.
- **No filtres por `hotel_id` a mano** (`.where(Model.hotel_id == ...)`): un test estático lo prohíbe en `infrastructure/database`. Las llaves foráneas compuestas `(hotel_id, id)` impiden mezclar hoteles.
- La API se conecta como `staysync_app`, que no puede saltarse RLS. Las migraciones y el seed usan el rol dueño.
- Las tareas programadas entran a un hotel con `hotel_transaction(...)`.
- Detalle: [backend/README.md](../backend/README.md#base-de-datos-multi-tenant).

### Formato de errores

Toda respuesta de error es `{"code", "message", "details"}`, con mensajes en español.

| Caso | Cómo se produce | Respuesta |
| --- | --- | --- |
| Dato inválido en un campo | `raise FieldValidationError("user_id", "El empleado no existe.")` | 422 `validation_error`, `details: {"user_id": ["..."]}` (el mensaje sale junto al campo) |
| Choque con el estado actual | `raise ConflictError("cleaning_task_not_assignable", "mensaje")` | 409 con ese código. `ConflictError.on_field(code, field, message)` agrega `details` por campo |
| No existe, es de otro hotel o de otra locación | `require_found("recurso", registro)` o `raise ResourceNotFoundError("recurso")` | 404 `not_found` |
| Rol sin permiso | el guard de la ruta | 403 `forbidden` |

**404 en lugar de 403** para lo ajeno: un registro de otro hotel, la tarea de otra locación o la tarea de otro empleado responden 404, igual que uno inexistente, para no revelar que existen (`ensure_task_can_be_taken` en `domain/cleaning/taking.py`, `ensure_task_belongs_to` en `domain/cleaning/progress.py`). La tabla completa de códigos está en [backend/README.md](../backend/README.md#formato-de-errores).

### Concurrencia

Dos personas pueden actuar sobre el mismo registro a la vez. El patrón es **bloquear la fila, decidir con lo que la otra persona dejó y escribir con un `UPDATE` condicional** que nunca pisa un estado que ya cambió (`infrastructure/database/cleaning_task_repository.py`):

```python
# 1. lock_for_assignment: SELECT ... FOR UPDATE (solo la fila de la tarea)
.where(CleaningTaskModel.id == task_id).with_for_update(of=CleaningTaskModel)

# 2. assign: UPDATE condicional por estado
update(CleaningTaskModel)
.where(CleaningTaskModel.id == assignment.task_id,
       CleaningTaskModel.status.in_(ASSIGNABLE_STATUSES))
```

Si el `UPDATE` no cambia filas (`rowcount == 0`) el caso de uso responde el mismo 409 (`take` en HU-26, `start` y `finish` en HU-27).

Para todo lo que toca **la cuenta de una reservación** (pagos, cargos, check-in, check-out, cambios de estancia) usa `PaymentRepository.lock_reservation_account(reservation_id)`: bloquea la reservación y lee su saldo ya con lo que otro pago acaba de confirmar. Ejemplo en `application/reservations/reservation_charges.py` (HU-19):

```python
account = require_found("reservation", await self._payments.lock_reservation_account(command.reservation_id))
ensure_can_add_charge(account.status)
```

Pruebas: lanza dos peticiones con `asyncio.gather` y comprueba que el resultado final es consistente (`test_two_simultaneous_assignments_leave_one_consistent_result`).

### Auditoría

Toda operación importante deja un registro en `audit_logs`, **en la misma transacción** (si se revierte, no queda). El caso de uso recibe el autor y la IP de forma explícita y usa el puerto `AuditLog`:

```python
await self._audit_log.record(
    AuditEntry.of_change(
        actor=AuditActor.hotel_user(command.assigned_by),
        action="cleaning_task_assigned",        # minúsculas con guion bajo
        entity_type="cleaning_task",
        entity_id=task.id,
        old_values={"status": task.status, "assigned_to": task.assigned_to},
        new_values={"status": CleaningTaskStatus.ASSIGNED, "assigned_to": command.assignee_id},
        ip_address=command.ip_address,
    )
)
```

En el router, `RequestContext` (`get_request_context`) trae la IP; `get_audit_log` entrega el `AuditLog` ligado a la transacción. Nunca se guardan claves con `password`, `hash`, `token` o `secret`. Detalle en [backend/README.md](../backend/README.md#bitácora-de-auditoría).

### Tiempo real

Un cambio que otra pantalla abierta debe ver emite un evento (`domain/realtime/events.py`). Son cuatro los que usan las pantallas de hoy:

| Evento | `entity_id` | Fábrica |
| --- | --- | --- |
| `reservation.changed` | reservación | `RealtimeEvent.reservation_changed(hotel_id, reservation_id, status)` |
| `room.status_changed` | habitación | `RealtimeEvent.room_status_changed(hotel_id, room_id, status, location_ids)` |
| `cleaning_task.changed` | tarea | `RealtimeEvent.cleaning_task_changed(hotel_id, task_id, room_id, status, location_ids)` |
| `maintenance_report.changed` | reporte de falla | `RealtimeEvent.maintenance_report_changed(hotel_id, report_id, room_id, status, location_ids)` |
| `notification.created` | aviso | `RealtimeEvent.notification_created(hotel_id, notification_id, user_id)`: solo le llega a ese usuario |

Cómo se emite:

1. El caso de uso **devuelve** los eventos en su resultado (`AssignedCleaningTask.events`); no los publica.
2. El router los publica con `RealtimeEventPublisher` **antes de responder, dentro de la transacción de la petición**:

```python
assigned = await assign_use_case.execute(AssignCleaningTaskCommand(...))
await publisher.publish(assigned.events)
```

`PostgresRealtimeEventPublisher` hace `pg_notify`; PostgreSQL entrega el `NOTIFY` solo cuando la transacción hace **commit** y lo descarta si hay rollback. Cada proceso de la API escucha con `LISTEN` y reparte por SSE (`GET /api/eventos`). Nunca publiques desde un `try/finally` ni después del commit a mano.

**El payload debe llevar `location_ids`.** El personal de limpieza solo recibe los eventos de su locación (`RealtimeAudience`): un evento sin `location_ids` no le llega. Para eventos de habitación, pasa `(room.location_id,)`; si dejas `location_ids` vacío y hay `room_id`, el publicador los completa leyendo `rooms`. Un evento de reservación no tiene locación y no llega a limpieza. Un evento no lleva entidades: solo qué cambió y a qué registro, la pantalla vuelve a consultar.

Detalle del canal en [backend/README.md](../backend/README.md#tiempo-real-tec-13); el lado del frontend está más abajo.

### Notificaciones internas y push

- La notificación interna es una fila de `staff_notifications` (`StaffNotificationRepository.add`, `domain/cleaning/notifications.py` arma el texto). Tipos: `room_dirty`, `task_assigned` y `maintenance_reported`.
- Después de guardarla se llama al puerto `PushNotifier` (`await self._push.send(notification)`), **dentro** de la transacción. `BackgroundPushNotifier` lo manda al celular tras el commit y llena `push_sent_at`; sin claves VAPID se usa `LoggingPushNotifier`, que solo escribe en el log. Ninguno hace fallar la operación (ver [decisiones.md](decisiones.md#el-push-sale-del-proceso-de-la-api-después-del-commit)).
- El caso de uso agrega a sus eventos un `notification.created` por aviso, con su destinatario: así sube el contador de la campana.
- **Un tipo de aviso nuevo** necesita su pantalla en `notification_path` (`domain/notifications/paths.py`), que usan el push y la lista, y su icono en `NotificationList.tsx`.
- Las pruebas sustituyen `get_push_notifier` y `get_realtime_event_publisher` por grabadores (`RecordingPush`, `RecordingPublisher` en `test_cleaning_assignment_api.py`).

### Fechas en la zona horaria del hotel

«Hoy», «hasta las 12:00» o «terminadas hoy» se calculan con `hotel_settings.timezone` (nombre IANA, por defecto `America/Mexico_City`), nunca con la zona del servidor ni UTC. Se lee con `HotelProfileReader.get_current()` y se pasa por `Clock` (`domain/ports/services.py`), que las pruebas sustituyen por `FakeClock`:

```python
profile = await self._hotel_profiles.get_current()
timezone = ZoneInfo(profile.timezone if profile is not None else DEFAULT_HOTEL_TIMEZONE)
today = self._clock.now().astimezone(timezone).date()
day_start = datetime.combine(today, time.min, tzinfo=timezone)
```

(`application/cleaning/list_cleaning_tasks.py`; para solo el día, `hotel_today` en `domain/panel/daily_panel.py`.) Los momentos se guardan como `timestamptz`; las fechas de estancia son `date`. En el frontend se muestran con `shared/format` y la zona `hotel_timezone` de la sesión.

### Evitar consultas N+1

Una lista cuesta **las mismas consultas** con 3 filas o con 300. Arma las pantallas en un lector (`*Reader`) con joins o `IN`, no consultando por fila. Y pruébalo: la prueba cuenta las sentencias con un evento de SQLAlchemy y exige que no crezcan (`test_the_list_costs_the_same_queries_whatever_the_number_of_tasks`):

```python
event.listen(app_engine.sync_engine, "before_cursor_execute", count)
await client.get(TASKS_URL, headers=manager_headers)
small = len(statements)
# ... se crean 25 tareas más ...
statements.clear()
await client.get(TASKS_URL, headers=manager_headers)
assert len(statements) == small
```

### Migraciones con Alembic

Hacen falta cuando cambia el esquema: tabla o columna nueva, restricción, índice, enum, política RLS o permisos (`GRANT`). No hacen falta si solo usas lo que ya existe: HU-25, HU-19 y TEC-13 no agregaron ninguna. Ejemplo de una migración solo de permisos: `0010_app_can_replace_reservation_rooms.py`.

1. Actualiza el modelo en `infrastructure/database/models/`.
2. Crea el archivo siguiente de `infrastructure/database/migrations/versions/`, con el número consecutivo (`0011_descripcion.py`; `revision = "0011"`, `down_revision = "0010"`). Alembic genera ids aleatorios: puedes partir de `uv run alembic revision --autogenerate -m "..."`, pero cambia el id al número consecutivo. Escribe `upgrade()` y `downgrade()`.
3. Lo que Alembic no autogenera (políticas RLS, permisos de `staysync_app`, vistas, funciones) se escribe a mano. Toda tabla de hotel necesita `hotel_id`, RLS y permisos para el rol de la API.
4. Verifica: `uv run staysync-migrate` y `uv run alembic check` (modelos y base no deben diferir; lo exige `tests/integration/test_database_migrations.py`, que también prueba el `downgrade`).
5. Actualiza [bdarchitecture.md](bdarchitecture.md).

Las migraciones corren con el rol dueño (`STAYSYNC_MIGRATIONS_DATABASE_URL`). Ver [backend/README.md](../backend/README.md#migraciones).

## Frontend

Todas las rutas son relativas a `frontend/src/`. El sistema de diseño completo está en [frontend/README.md](../frontend/README.md).

### Estructura de `features/`

Una carpeta por módulo. Ejemplo, `features/cleaning/` (HU-25 a HU-27):

| Archivo | Qué contiene |
| --- | --- |
| `cleaning-api.ts` | Tipos de la API, funciones `fetch*`/`assign*` sobre `hotelClient` y las **claves de consulta** (`cleaningQueryKeys`). |
| `use-cleaning.ts` | Hooks de TanStack Query: `useQuery` y `useMutation`. |
| `CleaningPage.tsx`, `MyTasksPage.tsx`... | Pantallas: exportan `Component` (se cargan con `lazy` en el router). |
| `*Dialog.tsx`, `*Card.tsx`... | Piezas de la pantalla. |
| `*.module.css` | Estilos con CSS Modules y tokens. |
| `*-labels.ts` | Textos y reglas de presentación. |
| `*.test.tsx`, `*-test-helpers.tsx` | Pruebas y datos de ejemplo. |

### Cliente de la API

Usa siempre `hotelClient` (`shared/auth`): manda el `Authorization: Bearer`, renueva la sesión una vez ante un 401 y lanza `ApiError` (`shared/api`) con `status`, `code`, `message` y `details`. `error.fieldMessage('campo')` devuelve el mensaje de un 422 o 409 por campo.

```ts
export function assignCleaningTask(taskId: number, userId: number): Promise<CleaningTask> {
  return hotelClient.request<CleaningTask>(`/limpieza/tareas/${String(taskId)}/asignar`, {
    method: 'POST',
    body: { user_id: userId },
  })
}
```

Las rutas son relativas a `/api`. Los errores se explican con el mensaje de la API (ya viene en español), por ejemplo un 409 con un toast de advertencia.

### Claves de TanStack Query e invalidación por eventos

Define las claves en una fábrica dentro de `<feature>-api.ts`, **bajo una raíz fija**:

```ts
export const cleaningQueryKeys = {
  all: ['cleaning'] as const,
  tasks: (filters) => ['cleaning', 'tasks', filters.locationId] as const,
  mine: ['cleaning', 'mine'] as const,
  ...
}
```

`RealtimeProvider` (`shared/realtime/`) lee los eventos del canal e invalida por prefijo según `QUERY_KEYS_BY_EVENT` (`shared/realtime/query-invalidation.ts`):

| Evento | Invalida |
| --- | --- |
| `reservation.changed` | `reservations`, `daily-panel`, `availability`, `room-board` |
| `room.status_changed` | `rooms`, `daily-panel`, `room-board`, `availability`, `maintenance` |
| `cleaning_task.changed` | `cleaning`, `daily-panel`, `room-board` |
| `maintenance_report.changed` | `maintenance`, `room-board` |
| `notification.created` | `notifications` |

Si tu feature nuevo debe refrescarse con un evento, su clave **debe colgar de una de esas raíces** o debes agregar una raíz nueva en ese archivo (una prueba, `query-invalidation.test.ts`, vigila que las fábricas no se separen de ellas). Los hooks de lectura usan `useFallbackPolling()` como `refetchInterval`: consulta cada 30 s solo mientras el canal está caído.

```ts
export function useMyTasks() {
  const refetchInterval = useFallbackPolling()
  return useQuery({ queryKey: cleaningQueryKeys.mine, queryFn: fetchMyTasks, refetchInterval, refetchOnWindowFocus: true })
}
```

Tras una mutación, invalida con `queryClient.invalidateQueries({ queryKey: cleaningQueryKeys.all })` en `onSettled`.

### Rutas, permisos y menú

- `app/route-access.ts`: `PATH_MODULES` dice qué módulos necesita cada ruta (basta **uno** de la lista). Lo leen el router y el menú, así no se desfasan. Una ruta sin declarar se niega.
- `ROLE_ONLY_PATHS` restringe además a ciertos roles (por ejemplo `/mis-tareas`, `/mis-tareas/:id` y `/pendientes` solo para `housekeeping`, aunque el gerente tiene el módulo).
- Registra la pantalla en `app/router.tsx` con `privatePage('/ruta', () => import('../features/...'))`. Una pantalla aún sin construir es `lazyPlaceholder('Nombre')`.
- El menú sale de `app/layouts/menu-config.ts` (`STAFF_MENU`, `HOUSEKEEPING_MENU`): cada ítem apunta a un `PrivatePath` y se muestra solo a los roles que pueden abrirlo.
- Para botones o bloques condicionales usa `<Can module="...">` o `useCan()`. Ningún otro código revisa roles.
- Si agregas un módulo: `permissions.ts`, `role-access.json` y el backend (ver [Permisos](#permisos-por-rol)).

### Estados de carga, vacío y error: `PageState`

Toda pantalla que carga datos renderiza su contenido dentro de `PageState` (`shared/design-system`). Prioridad: cargando, error (con «Reintentar») y vacío.

```tsx
<PageState
  isLoading={tasks.isPending}
  isError={tasks.isError && tasks.data === undefined}
  errorMessage="No pudimos cargar tus tareas. Inténtalo de nuevo."
  onRetry={() => void tasks.refetch()}
  isEmpty={items.length === 0}
  empty={{ icon: ClipboardCheck, title: 'No tienes tareas por ahora', description: '...' }}
>
  ...
</PageState>
```

### Design system y tokens

Componentes de `shared/design-system` (se importan de `index.ts`): `Button`, `Modal`, `SidePanel`, `Table`, `StatusBadge`, `FormField`, `useToast`... Estilos con CSS Modules y los **tokens semánticos** (`--surface-*`, `--text-*`, `--action-*`, `--status-*`), no con colores sueltos ni con las escalas directas. Los colores de estado salen de `status/status-map.ts` y siempre llevan su texto. Si agregas un par texto/fondo, agrégalo a `contrast-pairs.ts`. La galería de componentes está en `/dev/componentes` (solo en desarrollo). Un botón que cambia datos usa `requiresConnection` (o `type="submit"`) para quedar deshabilitado sin internet.

### Mobile-first y accesibilidad

- Diseña primero para celular (360 px) y luego escritorio (>= 1024 px). Limpieza trabaja casi siempre en el teléfono.
- **Objetivos táctiles de 44 px o más** (`--touch-target`), de 48 px en las pantallas de limpieza (`--touch-target-housekeeping`, `size="lg"`).
- **El estado nunca se transmite solo con color**: siempre va el texto (`StatusBadge`), un ícono o un patrón.
- **Foco y Esc**: los paneles y diálogos usan `Modal` y `SidePanel` (Radix Dialog): foco atrapado, cierre con Esc y el foco vuelve a quien los abrió. No construyas diálogos a mano.
- Todo control tiene nombre accesible (`aria-label` en botones de ícono: `IconButton` exige `label`), formularios con `FormField`, y el contraste cumple WCAG AA.

### No pongas botones que no hacen nada

Si una acción pertenece a una historia que aún no existe, **no la muestres**. Deja un espacio preparado para que esa historia lo llene sin tocar la pantalla ni sus pruebas:

| Espacio | Archivo | Para qué |
| --- | --- | --- |
| `ROOM_ACTIONS` | `features/room-board/room-actions.tsx` | Acciones del panel lateral de una habitación (HU-25 agregó «Asignar limpieza»). |
| `TASK_ACTIONS` | `features/cleaning/housekeeping-actions.tsx` | Botones principales de las tarjetas y el detalle de «Mis tareas» (HU-27: «Iniciar limpieza» y «Terminar»). |
| `TASK_SECONDARY_ACTIONS` | `features/cleaning/housekeeping-actions.tsx` | Acciones secundarias del detalle de una tarea. HU-28 agregó «Reportar falla». |

Cada acción es un objeto `{ id, render }` cuyo `render` devuelve `null` si no aplica a esa fila, rol o estado.

## Pruebas

Se espera cobertura en los tres niveles. Una historia sin pruebas no está terminada.

### Dominio y casos de uso (`backend/tests/unit/`)

Sin base de datos ni HTTP. Prueba cada regla y cada error (con su código y mensaje) y el caso de uso con **fakes** de los puertos (`tests/unit/fakes.py`: `InMemoryUserRepository`, `FakeClock`, `RecordingAuditLog`...). Ejemplo: `test_cleaning_assignment.py`. Si el caso de uso audita, publica o notifica, comprueba que lo hace y que **no** lo hace cuando no corresponde (por ejemplo, asignar otra vez al mismo empleado).

### Integración de la API (`backend/tests/integration/`)

Contra PostgreSQL real, con el cliente `httpx` de los fixtures. Una historia con endpoints cubre:

- **Permisos por rol**: cada rol permitido responde bien y el resto 403; sin sesión, 401.
- **Aislamiento entre hoteles**: un hotel nunca ve ni modifica datos de otro (404, y la respuesta no filtra identificadores). Fixture `two_hotels`, ayudas en `tenancy.py`.
- **Reglas y errores**: 422 por campo y 409 con su código.
- **Auditoría**: la fila de `audit_logs` con la acción y los valores.
- **Eventos**: el evento publicado, con su `location_ids` (se sustituye el publicador por un grabador).
- **Concurrencia**: peticiones simultáneas con `asyncio.gather`.
- **Consultas constantes** en las listas.

Ejemplo completo: `test_cleaning_assignment_api.py`. Mismos principios en `test_cleaning_progress_api.py` y `test_reservation_charges_api.py`.

**Fixtures** (`tests/integration/conftest.py`): `client` y `app` (la aplicación con la base de pruebas y un `FakeClock`), `session_factory` (rol dueño, para preparar y leer datos), `app_engine` (rol de la API), `create_hotel`/`hotel_id`, `create_location`, `create_room_type`, `create_room`, `create_user`, `login`/`bearer`, `manager_headers` y `two_hotels`. Las pruebas insertan filas con SQL o con estas fábricas y leen el resultado con `session_factory`.

**Bases por worker.** Con `pytest -n auto` cada worker de xdist usa su propia base (`staysync_test_gwN`), copiada de una plantilla migrada una sola vez. Sin `-n` se usa `staysync_test`. Las pruebas con presupuesto de tiempo llevan `@pytest.mark.perf` y se corren aparte y en serie. Las bases de pruebas deben terminar en `_test`: las pruebas vacían todas las tablas. Detalle en [backend/README.md](../backend/README.md#pruebas-en-paralelo-pytest-xdist).

### Frontend (`frontend/src/`, Vitest y React Testing Library)

- Pruebas junto al código (`*.test.ts(x)`). Se simula la API con `mockApi` y `apiFailure`, se inicia sesión con `signInAs(rol)` y se pinta con `renderWithProviders` (`shared/testing/`). Los datos de ejemplo van en un `*-test-helpers.tsx` del feature.
- Qué probar: los tres estados de `PageState`, que cada rol vea y use solo lo suyo, los errores 409 y 422 con su mensaje, que los botones de acción aparezcan solo cuando aplican, y la **invalidación por eventos** (`RoomBoardRealtime.test.tsx` usa `controllableStream` y `serverEvent` de `shared/realtime/test-streams`).
- Consulta por rol y nombre accesible (`getByRole`), como lo haría una persona usuaria.
- Un cambio de permisos exige actualizar `permissions.test.ts` y el JSON compartido.
