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
`STAYSYNC_`; copia `backend/.env.example` a `backend/.env` para cambiarlas. Los tres secretos de tokens son
obligatorios (mínimo 32 caracteres y distintos entre sí): la API no arranca sin ellos. `compose.yml` y
`.env.example` traen valores **solo de desarrollo**; en cualquier otro entorno genera los tuyos
(`python -c "import secrets; print(secrets.token_urlsafe(48))"`). Los tests definen los suyos en `tests/conftest.py`. Variables:

| Variable | Valor por defecto | Descripción |
| --- | --- | --- |
| `STAYSYNC_DATABASE_URL` | (obligatoria) | PostgreSQL de la API de los hoteles, con el rol `staysync_app` (driver `postgresql+asyncpg`) |
| `STAYSYNC_PLATFORM_DATABASE_URL` | — | PostgreSQL del panel de StaySync y sus comandos, con el rol `staysync_platform` |
| `STAYSYNC_MIGRATIONS_DATABASE_URL` | — | PostgreSQL con el rol **dueño** del esquema; solo lo usan las migraciones y `staysync-seed-dev` |
| `STAYSYNC_APP_DB_PASSWORD` | — | Contraseña que `staysync-migrate` asigna a `staysync_app` |
| `STAYSYNC_PLATFORM_DB_PASSWORD` | — | Contraseña que `staysync-migrate` asigna a `staysync_platform` |
| `STAYSYNC_HOTEL_TOKEN_SECRET` | (obligatoria para la API) | Secreto que firma los tokens de la app de los hoteles |
| `STAYSYNC_PLATFORM_TOKEN_SECRET` | (obligatoria para la API) | Secreto de los tokens del panel de StaySync |
| `STAYSYNC_SUPPORT_TOKEN_SECRET` | (obligatoria para la API) | Secreto de los tokens de acceso de soporte |
| `STAYSYNC_TOTP_ENCRYPTION_KEY` | (obligatoria para la API) | Llave Fernet que cifra los secretos del segundo factor del panel. Para rotarla: la nueva primero y la anterior después de una coma |
| `STAYSYNC_COOKIE_SECURE` | `true` | La cookie del refresh token solo viaja por HTTPS; `false` solo en desarrollo local (compose lo pone en `false`) |
| `STAYSYNC_HOTEL_SESSION_IDLE_TIMEOUT_MINUTES` | `480` | Inactividad (8 h) antes de que expire una sesión de la app de los hoteles |
| `STAYSYNC_PLATFORM_SESSION_IDLE_TIMEOUT_MINUTES` | `30` | Inactividad antes de que expire una sesión del panel |
| `STAYSYNC_HOTEL_SESSION_MAX_LIFETIME_HOURS` / `STAYSYNC_PLATFORM_SESSION_MAX_LIFETIME_HOURS` | `12` / `12` | Duración absoluta máxima de una sesión, aunque haya actividad |
| `STAYSYNC_ACCESS_TOKEN_LIFETIME_MINUTES` | `15` | Vigencia del access token |
| `STAYSYNC_LOGIN_MAX_ATTEMPTS` / `STAYSYNC_LOGIN_ATTEMPT_WINDOW_MINUTES` | `5` / `15` | Intentos fallidos permitidos por correo e IP dentro de la ventana |
| `STAYSYNC_RESEND_API_KEY` | — | (opcional) Clave de Resend. Vacía: el worker usa el envío por consola (solo escribe el correo en su log) |
| `STAYSYNC_EMAIL_FROM` | — | Dirección remitente (dominio verificado en Resend); obligatoria si hay clave. El nombre que se ve es el del hotel |
| `STAYSYNC_REALTIME_HEARTBEAT_INTERVAL_SECONDS` | `25` | Segundos entre los `: ping` del canal de eventos `/api/eventos` |
| `STAYSYNC_EMAIL_WORKER_INTERVAL_SECONDS` | `15` | Segundos entre pasadas del worker de correos |
| `STAYSYNC_EMAIL_WORKER_BATCH_SIZE` | `20` | Correos que toma el worker por hotel y pasada |
| `STAYSYNC_EMAIL_REQUEST_TIMEOUT_SECONDS` | `10` | Tiempo máximo de cada petición a Resend |
| `STAYSYNC_EMAIL_RETRY_BASE_DELAY_SECONDS` | `60` | Espera antes del primer reintento; los siguientes esperan 5 y 25 veces más |
| `STAYSYNC_VAPID_PUBLIC_KEY` / `STAYSYNC_VAPID_PRIVATE_KEY` / `STAYSYNC_VAPID_SUBJECT` | — | (opcionales, las tres o ninguna) Claves VAPID de las notificaciones push y contacto (`mailto:` o `https://`). Se generan con `uv run staysync-generate-vapid-keys` |
| `STAYSYNC_STORAGE_BACKEND` | `local` | Almacenamiento privado de archivos (fotos de fallas): `local` o `s3` |
| `STAYSYNC_STORAGE_LOCAL_PATH` | — | Carpeta raíz del almacenamiento `local` (obligatoria con `local`). En Docker la imagen y `compose.yml` la fijan en `/var/lib/staysync/storage`, el volumen `staysync_storage` |
| `STAYSYNC_S3_BUCKET` | — | Bucket privado del almacenamiento `s3` (obligatoria con `s3`) |
| `STAYSYNC_S3_REGION` | — | (opcional) Región del bucket |
| `STAYSYNC_S3_ENDPOINT_URL` | — | (opcional) Solo para servidores compatibles con S3 (MinIO, R2...); vacía en AWS |
| `STAYSYNC_S3_ACCESS_KEY_ID` / `STAYSYNC_S3_SECRET_ACCESS_KEY` | — | (opcionales) Credenciales de S3; sin ellas boto3 usa su cadena habitual (entorno, rol IAM) |
| `STAYSYNC_PUBLIC_APP_URL` | — | URL pública de la aplicación web (enlaces en correos). Obligatoria para dar de alta usuarios: sin ella la invitación fallaría. `compose.yml` usa `http://localhost:3000` |
| `STAYSYNC_ACCOUNT_SETUP_TOKEN_LIFETIME_HOURS` | `72` | Vigencia del enlace con el que un usuario nuevo define su contraseña |
| `STAYSYNC_PASSWORD_RESET_TOKEN_LIFETIME_MINUTES` | `60` | Vigencia del enlace de recuperación de contraseña |

## Fotos de fallas (TEC-12)

Las fotos de los reportes de mantenimiento se guardan **privadas** en `hotels/{hotel_id}/maintenance/{uuid}.jpg`
(esa ruta va en `maintenance_reports.photo_path`), en una carpeta/volumen o en S3 según `STAYSYNC_STORAGE_BACKEND`.
Nunca hay URL pública: solo se descargan con `GET /api/mantenimiento/reportes/{id}/foto`.

- **Procesamiento** (`PillowPhotoProcessor`): detecta el tipo por el contenido (no por extensión ni `Content-Type`) y solo acepta
  JPEG, PNG y HEIC de hasta 10 MB y 50 megapíxeles; si no, 422 con el campo `photo` («La foto pesa más de 10 MB», «Solo se aceptan fotos JPEG, PNG o HEIC»).
  Aplica la orientación EXIF, **elimina los metadatos** (GPS, cámara, fecha), aplana la transparencia sobre blanco, pasa a sRGB, reduce a 1600 px
  como máximo (sin agrandar) y guarda JPEG de calidad 82.
- **Almacenamiento local**: valida que la clave sea una ruta relativa (rechaza `..`, rutas absolutas y enlaces que salgan de la raíz) y escribe de forma atómica.
  Monta la carpeta en un volumen persistente (`compose.yml` ya lo hace para el backend; el worker y el scheduler no la usan). Si hay varias réplicas del backend, usa S3 o un volumen compartido.
- **S3**: boto3 con `anyio.to_thread` (cliente bloqueante y seguro entre hilos; no se agrega aioboto3). No se envía ACL: deja activo «Block all public access» en el bucket.
- **Descarga**: responde `image/jpeg` con `Cache-Control: private, no-store` y `X-Content-Type-Options: nosniff`. 404 si el reporte no existe, es de otro hotel (RLS) o no tiene foto.
  Pueden verla los tres roles (módulo `housekeeping`): limpieza reporta y el gerente y la recepción dan seguimiento.
- **Reportes (HU-28)**: `POST /api/mantenimiento` recibe `multipart/form-data` (`room_id`, `description`, `blocks_room` y `photo` opcional).
  `StagedMaintenancePhotos` guarda la foto antes del insert y la borra si la transacción no se confirma. El proxy debe aceptar cuerpos de más de 10 MB
  (`client_max_body_size 11m` en `frontend/nginx.conf`).
- **Seguimiento (HU-28)**: `GET /api/mantenimiento` (`status` repetible, `location_id`, paginado) y `GET /api/mantenimiento/{id}` son de `front_desk`;
  `PATCH /api/mantenimiento/{id}` (`{"status": "in_progress"}`) y `POST /api/mantenimiento/{id}/cerrar` (`resolution_notes`) son del gerente. Un cambio
  que ya no aplica responde 409 `maintenance_report_invalid_transition`.

## API

La API de los hoteles vive bajo `/api/...` y la del panel de StaySync bajo `/api/plataforma/...`.
`GET /api/health` responde `{"status": "ok", "version": "...", "database": "ok"}`; si la base de datos no
contesta `SELECT 1`, responde 503 con `{"status": "degraded", "database": "error", ...}`.

### Formato de errores

Toda respuesta de error es JSON `{"code": str, "message": str, "details": object | null}`; los mensajes
están en español. El `code` es estable (el frontend se basa en él) y `details` solo se llena en 404 de
recursos (`{"resource": ...}`), en 422 y 409 de campo (`{campo: [mensajes]}`, el mensaje sale junto al campo), en los 409 que bloquean una operación (un conteo) y en 429 (`{"retry_after_seconds": n}`). Los 401 incluyen `WWW-Authenticate: Bearer`.
`/api/health` conserva su propio cuerpo.

| Estado | `code` | Cuándo |
| --- | --- | --- |
| 401 | `invalid_credentials` | Correo o contraseña incorrectos en el login (mismo mensaje para correo desconocido, usuario desactivado o sin contraseña) |
| 401 | `session_expired` | «Tu sesión expiró»: sin token, token inválido, de otro tipo o vencido, sesión revocada o inactiva, refresh token reutilizado o usuario desactivado. El frontend responde pidiendo `refresh` una vez |
| 403 | `hotel_unavailable` | «Hotel suspendido, contacta a StaySync»: hotel suspendido o cancelado, en el login, en el refresh y en **cada** petición |
| 403 | `forbidden` | El rol del usuario no incluye el módulo |
| 404 | `not_found` | El recurso no existe **o pertenece a otro hotel**; ruta inexistente |
| 405 | `method_not_allowed` | Método HTTP no permitido en la ruta |
| 409 | `conflict` | Correo o identificador de hotel ya existentes (comandos de consola) |
| 409 | `email_unavailable` | El correo ya lo usa una cuenta de StaySync, de este hotel o de otro; el mensaje no revela de cuál. `details: {"email": [mensaje]}` |
| 422 | `cannot_deactivate_self` | Un usuario intentó desactivar su propia cuenta |
| 422 | `cannot_change_own_role` | Un gerente intentó cambiar su propio rol. `details: {"role": [mensaje]}` |
| 409 | `location_name_unavailable` | Ya hay una locación con ese nombre en el hotel (sin distinguir mayúsculas). `details: {"name": [mensaje]}` |
| 409 | `location_has_active_rooms` | «Desactiva primero sus habitaciones». `details: {"active_rooms": n}` |
| 409 | `location_has_housekeeping_users` | La locación aún tiene personal de limpieza activo asignado (el mensaje dice cuántas personas). `details: {"housekeeping_users": n}` |
| 409 | `room_type_name_unavailable` | Ya hay un tipo de habitación con ese nombre en el hotel (sin distinguir mayúsculas). `details: {"name": [mensaje]}` |
| 409 | `room_type_has_active_rooms` | «Desactiva primero sus habitaciones». `details: {"active_rooms": n}` |
| 409 | `user_already_active` | Reenviar la invitación a un usuario que ya definió su contraseña |
| 429 | `too_many_attempts` | «Demasiados intentos. Intenta de nuevo en N minutos.»: más de 5 intentos fallidos por correo e IP en 15 min. Lleva `Retry-After` (segundos) y `details: {"retry_after_seconds": n}` |
| 422 | `validation_error` | Datos inválidos (`details` con los campos) o referencia a un registro inexistente/de otro hotel |
| 500 | `internal_error` | Error inesperado; mensaje genérico, sin detalles internos (se registran en el log) |
| otros | `http_error` | Otro error HTTP sin código propio |

## Sesiones y tokens (TEC-04)

**Tres familias de tokens**, JWT firmados (PyJWT, HS256). Cada familia tiene su propio secreto y su propia
audiencia, y uno nunca se acepta donde se espera otro (hay un test con todas las combinaciones):

| Token | Secreto | Audiencia (`aud`) | Vigencia |
| --- | --- | --- | --- |
| Acceso de la app de los hoteles | `STAYSYNC_HOTEL_TOKEN_SECRET` | `staysync-hotel` | 15 min |
| Refresh de la app de los hoteles | `STAYSYNC_HOTEL_TOKEN_SECRET` | `staysync-hotel-refresh` | lo que dure la sesión (12 h) |
| Acceso del panel de StaySync | `STAYSYNC_PLATFORM_TOKEN_SECRET` | `staysync-platform` | 15 min |
| Refresh del panel | `STAYSYNC_PLATFORM_TOKEN_SECRET` | `staysync-platform-refresh` | lo que dure la sesión |
| Código pendiente del panel | `STAYSYNC_PLATFORM_TOKEN_SECRET` | `staysync-platform-mfa` | 5 min |
| Configuración pendiente del segundo factor | `STAYSYNC_PLATFORM_TOKEN_SECRET` | `staysync-platform-mfa-setup` | 15 min |
| Acceso de soporte (solo lectura) | `STAYSYNC_SUPPORT_TOKEN_SECRET` | `staysync-support` | 60 min como máximo |

Claims: `sub` (id del usuario), `sid` (id de la sesión), `hid` (hotel; los tokens de plataforma no lo
llevan), `role`, `iat`, `exp`, `jti` y, en soporte, `ro: true`. La vigencia (`exp`) se compara con el `Clock`
de la aplicación, no con el reloj de PyJWT. `JwtTokenService` (`infrastructure/security`) emite y valida; los
tokens de soporte solo existen en el servicio (sin endpoints: los agrega HU-42).

**Sesión.** `user_sessions` (hoteles) y `platform_sessions` (panel) guardan el SHA-256 del refresh token
**vigente** en `refresh_token_hash`:

1. `POST /api/auth/login` crea la sesión, firma los dos tokens y responde `{access_token, token_type, expires_in,
   user}`; el refresh token **no** va en el cuerpo, sino en una cookie.
2. Cada petición: se decodifica el access token, `get_hotel_scope` fija el hotel con el `hid` firmado, se carga la
   sesión por `sid` y se verifica que no esté revocada, inactiva ni vencida, que el usuario esté activo y que el
   hotel esté en `trial` o `active`. Si no, 401 `session_expired` o 403 `hotel_unavailable`. Se actualiza
   `last_activity_at`.
3. `POST /api/auth/refresh` (solo cookie) verifica el refresh token, fija el hotel con su `hid`, carga la sesión
   y compara el hash. **Si el hash no coincide, es un token ya usado: se revoca la sesión completa** y responde
   401 (esa revocación se confirma aunque la petición falle, por eso la ruta devuelve el error en lugar de
   lanzarlo). Si coincide, emite un access token y un refresh token nuevos y guarda el hash del nuevo (rotación).
   Dos refresh simultáneos con el mismo token no pueden ganar los dos: gana uno y el otro cuenta como reutilización.
4. `POST /api/auth/logout` revoca solo la sesión actual y borra la cookie (204); `GET /api/auth/me` devuelve el
   usuario, su rol, su locación, el nombre del hotel y la zona horaria.

- **Expiración.** Inactividad: 8 h en la app de los hoteles y 30 min en el panel; vigencia absoluta: 12 h en
  ambos (todo configurable). `last_activity_at` se actualiza en cada petición autenticada y en cada refresh.
- **Cookies.** El refresh token va en una cookie `httpOnly`, `SameSite=Strict` y `Secure` (configurable con
  `STAYSYNC_COOKIE_SECURE`). Hoteles: `staysync_refresh` con `Path=/api/auth`. Panel: `staysync_platform_refresh` con
  `Path=/api/plataforma/auth`; así las dos sesiones nunca se mezclan. El access token solo viaja en el JSON y el
  frontend lo guarda en memoria.
- **Hotel suspendido o cancelado.** Se valida en el login (solo se revela si la contraseña es correcta), en el
  refresh (que además borra la cookie) y en **cada** petición: el efecto es inmediato, aunque el access token siga
  vigente. Al reactivarlo, la sesión vuelve a funcionar.
- **Revocar todas las sesiones.** `RevokeAllSessions(repositorio, clock).execute(owner_id)`
  (`application/sessions`) cierra todas las sesiones abiertas de un usuario del hotel (con el contexto del hotel
  activo) o de un miembro de StaySync, según el repositorio que reciba (`get_revoke_all_hotel_sessions` en la API).
  Lo usan HU-02, HU-04, HU-05, HU-37 y HU-44. `execute(owner_id, except_session_id=None)` deja abierta la sesión indicada (HU-44: la desde la que se cambia la contraseña).
- **Panel de StaySync.** Usa las mismas piezas (`SessionLifecycle`) con su familia de tokens, su tabla y su cookie;
  ver «Panel de StaySync».
- **Límite de intentos de inicio de sesión.** Máximo 5 intentos fallidos por (ámbito, correo, IP) en 15 min; el
  sexto recibe 429. Los intentos viven en la tabla `login_attempts` de PostgreSQL (sin `hotel_id` ni RLS, ver
  `docs/bdarchitecture.md`), no en memoria, así que el límite es el mismo con varios procesos. Cada operación usa
  su **propia transacción**: un login fallido hace que la petición lance un error y revierta su transacción, pero el
  intento debe quedar guardado. Un login correcto borra los intentos de esa llave y cada intento nuevo borra los de
  más de 24 h. `LoginAttemptLimiter` es genérico (`scope = hotel | platform`) y lo usa también el panel, para la contraseña y para los códigos.

## Permisos por rol (TEC-05)

- **Matriz única.** `domain/access/role_access.py` (`ROLE_ACCESS`: módulos y módulo de inicio de `manager`, `receptionist` y
  `housekeeping`; el gerente incluye todo lo de la recepcionista) y `domain/access/platform_access.py`
  (`PLATFORM_ROLE_ACCESS`: `super_admin` y `support`, con sus propios módulos; nunca se mezcla con la de los hoteles).
- **Proteger una ruta.** Cada ruta no pública declara su permiso con `dependencies=[Depends(require_module(Module.REPORTS))]`
  o, si es de cualquier rol autenticado, `Depends(require_authenticated_role())` (`api/access_control.py`). Sin sesión: 401;
  rol sin el módulo: 403 `forbidden` «No tienes permiso para realizar esta acción».
- **Lectura y escritura separadas.** Cuando un catálogo lo leen más roles que quienes lo modifican, su lectura tiene un módulo propio (`locations` y `rooms`: los tres roles; `room_types`: gerente y recepcionista) y la escritura pide `configuration` (gerente). Cada ruta declara un solo módulo; `test_access_matrix` verifica el de cada método de locaciones, tipos de habitación y habitaciones.
- **Pruebas.** `tests/unit/test_access_matrix.py` recorre todas las rutas y falla si alguna no pública no declara su permiso;
  `tests/integration/test_permission_matrix.py` llama cada endpoint protegido con cada rol y compara contra
  `tests/fixtures/role-access.json`, la misma matriz que verifica el frontend (`permissions.test.ts`). Si cambias una matriz,
  cambia el JSON y la otra mitad.

## Panel de StaySync (HU-34, HU-36 y HU-38 a HU-41)

La API del panel vive en `/api/plataforma` y se conecta como `staysync_platform`
(`STAYSYNC_PLATFORM_DATABASE_URL`, obligatoria para la API). Sus rutas se protegen con
`require_platform_module(...)` o `require_platform_member()` (`api/platform_dependencies.py`).

**Primer super admin:** el comando muestra un enlace de un solo uso para definir la contraseña; no lo envía por correo.

```bash
uv run staysync-create-super-admin --name "Nombre" --email correo@ejemplo.com
```

Si ya hay un super admin activo, se niega salvo con `--force` (rescate si nadie puede entrar).

| Ruta | Qué hace |
| --- | --- |
| `POST /auth/login` | Contraseña. `status`: `authenticated` (sesión), `mfa_required` (`mfa_token`) o `mfa_setup_required` (`setup_token`) |
| `POST /auth/mfa` | `mfa_token` y código de 6 dígitos: abre la sesión |
| `POST /auth/refresh`, `POST /auth/logout`, `GET /auth/me` | Igual que en los hoteles, con la cookie del panel |
| `GET /auth/password/token/{token}`, `POST /auth/password/reset` | Definir la contraseña con el enlace |
| `POST /mfa/configurar` | Secreto nuevo y su `otpauth://`; con la sesión o con el `setup_token` |
| `POST /mfa/activar` | Lo activa con un código válido; durante el login también abre la sesión |
| `POST /mfa/desactivar` | Contraseña y código. 409 `mfa_required` para un super admin |
| `POST /equipo/{id}/restablecer-mfa` | Solo super admin, a otro miembro; cierra sus sesiones |
| `GET /hoteles` | Lista paginada (`page`, `page_size` hasta 100) ordenada por nombre. `search` busca parte del nombre o del identificador (`slug`), sin importar mayúsculas ni acentos; `status` filtra por estado. Módulo `hotel_list` (super admin y soporte) |
| `POST /hoteles` | Solo super admin. Alta de un hotel y de su primer gerente en una transacción: `name`, `slug`, `timezone`, `status` (`trial` o `active`), `contact_email`, `contact_phone`, `manager_full_name`, `manager_email`. `provision_hotel()` crea las políticas por defecto y los cuatro cargos extra; el gerente recibe su enlace de alta. 409 `slug_unavailable` o `email_unavailable` (con el campo en `details`) sin crear nada. Registra `hotel_created` y `manager_invited`; en la bitácora del hotel, `user_created` con el miembro como autor. 201 con el detalle |
| `POST /hoteles/{id}/suspender`, `/reactivar`, `/cancelar` | Solo super admin. Cambian el estado: prueba o activo → suspendido o cancelado; suspendido → activo o cancelado; cancelado no cambia (409 `invalid_hotel_transition`). Suspender y cancelar piden `reason`; cancelar pide además `confirmation` igual al identificador (422 en `confirmation`). Registran `hotel_suspended`, `hotel_reactivated` o `hotel_cancelled` con el estado anterior, el nuevo y el motivo. 200 con el detalle |
| `POST /hoteles/{id}/gerentes` | Solo super admin. Invita a otro gerente (`full_name`, `email`) con las reglas de HU-03: 422 por campo, 409 `email_unavailable`. Un hotel cancelado responde 409 `hotel_cancelled`. Registra `manager_invited` y, en la bitácora del hotel, `user_created` con el miembro como autor. 201 con el detalle |
| `POST /hoteles/{id}/gerentes/{usuario}/reenviar-invitacion` | Soporte y super admin. Envía un enlace de alta nuevo a un gerente sin contraseña; los anteriores dejan de servir. 404 si el usuario no es gerente de ese hotel; 409 `user_already_active` si ya definió su contraseña. Registra `manager_invitation_resent` y, en el hotel, `invitation_resent`. 200 con el detalle |
| `GET /hoteles/{id}` | El hotel, sus gerentes (`has_password` en lugar del hash) y sus 50 entradas más recientes de `platform_audit_logs`. 404 si no existe |
| `PATCH /hoteles/{id}` | Solo super admin (`hotel_lifecycle`). Edición parcial de `name`, `contact_email` y `contact_phone` (`null` o vacío limpia un contacto); el `slug` no se puede cambiar. Escribe `hotel_updated` con los campos que cambiaron |

TOTP de 6 dígitos con ±1 intervalo de tolerancia (`PyotpTotpService`). Los accesos y los cambios del segundo factor
quedan en `platform_audit_logs`.

## Usuarios del hotel (HU-03, HU-04, HU-05)

Solo el gerente (módulo `users`).

| Endpoint | Qué hace |
| --- | --- |
| `GET /api/usuarios` | Lista paginada (`page`, `page_size` hasta 100) ordenada por nombre y id. Filtros `role` y `status` (`active`, `inactive`, `pending`). Cada usuario trae `location` (solo limpieza), `last_login_at` y `pending_activation` (sin contraseña todavía) |
| `POST /api/usuarios` | Crea el usuario (201). `full_name`, `email` (se guarda en minúsculas) y `role` son obligatorios. `location_id` es obligatorio para `housekeeping` (locación **activa** del hotel) y se **rechaza con 422** para los otros roles |
| `POST /api/usuarios/{id}/reenviar-invitacion` | 202. Solo si el usuario no tiene contraseña (409 `user_already_active`); otro hotel: 404 |
| `GET /api/usuarios/{id}` | Detalle: lo mismo que la lista más `last_modified_by` (`{id, full_name}`) y `last_modified_at`, tomados de la última entrada de bitácora `user_updated` del usuario; `null` si nunca se modificó (el alta y el reenvío de invitación no cuentan). Otro hotel: 404 |
| `PATCH /api/usuarios/{id}` | Edición parcial (200 con el detalle): `full_name`, `email`, `role`, `location_id`; solo cambia lo que se envía (`location_id: null` limpia la locación). Mismas reglas que el alta |
| `POST /api/usuarios/{id}/desactivar` | 200 con el detalle. `is_active = false`, **todas** las sesiones revocadas (cada petición valida su sesión: el access token vigente falla en la siguiente), enlaces sin usar invalidados y entrada `user_deactivated`, en una transacción. Su cuenta propia: 422 `cannot_deactivate_self`. Ya inactivo: **idempotente** (200, sin escribir ni registrar bitácora) |
| `POST /api/usuarios/{id}/reactivar` | 200 con el detalle. `is_active = true` y entrada `user_reactivated`. Sus sesiones siguen cerradas (vuelve a iniciar sesión). Ya activo: idempotente. Un usuario que nunca activó su cuenta necesita que se le reenvíe la invitación (el enlace se invalidó al desactivarlo) |

- **Correo único en toda la plataforma.** Antes de insertar se consulta `auth_find_user_by_email()` (cruza hoteles a propósito); el índice único `users_email_lower_uq` cubre la carrera y devuelve el mismo 409 `email_unavailable`.
- **Una sola transacción** (la de la petición): usuario sin contraseña, token `account_setup`, correo `account_setup` en la cola y entrada de bitácora (`user_created`). Si algo falla, no queda nada. El token se genera con `secrets` (256 bits), solo se guarda su SHA-256 y vence en 72 h (configurable). El enlace `{STAYSYNC_PUBLIC_APP_URL}/activar-cuenta?token=…` viaja en la variable secreta `setup_link`, que el worker borra al enviar; el nombre del hotel es la marca del correo (encabezado, pie y saludo).
- **Reenviar** marca `used_at` en todos los tokens `account_setup` sin usar del usuario, emite uno nuevo, encola otro correo y registra `invitation_resent`.
- **Editar (HU-04).** `UserFieldRules` (`application/users`) es la única fuente de las reglas de campos: la usan el alta y la edición. La locación solo existe para `housekeeping`: si el rol deja de serlo se limpia, y si pasa a serlo es obligatoria; una locación sin cambio no se vuelve a validar (pudo cerrarse después). Todo en una transacción:
  - Sin cambios reales (PATCH que repite los valores): 200 con el usuario tal cual, sin escribir ni registrar bitácora.
  - Cambio de correo: debe ser único en StaySync (mismo 409 `email_unavailable` que el alta; el índice único cubre la carrera), se invalidan todos los enlaces sin usar del usuario (cualquier propósito) y, si sigue pendiente de activar, se emite un `account_setup` nuevo y la invitación sale al correo **nuevo**.
  - Cambio de rol: se revocan **todas** las sesiones del usuario (`RevokeAllSessions`). Un gerente no puede cambiar **su propio** rol (422 `cannot_change_own_role`, `details: {role: [...]}`) para no quedarse sin acceso; sí puede editar sus demás datos.
  - Bitácora: una entrada `user_updated` con solo los campos que cambiaron, `{antes}` en `old_values` y `{después}` en `new_values`.
- **Desactivar (HU-05).** No borra nada: el usuario, sus sesiones (revocadas), sus tokens y las filas de bitácora quedan; las reservaciones, pagos y cortes que lo referencian siguen apuntando a él. Un usuario inactivo no puede iniciar sesión (401 `invalid_credentials`, el mismo de un correo desconocido), no recibe enlace de recuperación (202 igual que siempre, sin token ni correo) y no puede refrescar. La «última modificación» del detalle también cuenta desactivar y reactivar. Si el hotel se queda sin gerente activo, StaySync le da uno nuevo (`staysync-create-manager`; el panel es HU-41): no hay regla que lo impida.
- Código: `application/users` (casos de uso), `infrastructure/database/auth_tokens.py`. El formulario del usuario elige la locación de `GET /api/locaciones` (solo las activas).

## Locaciones (HU-06)

Lectura para los tres roles (módulo `locations`); escritura solo para el gerente (módulo `configuration`). Sin `DELETE`: una locación la referencian habitaciones, personal y reservaciones, así que solo se desactiva.

| Endpoint | Qué hace |
| --- | --- |
| `GET /api/locaciones` | Locaciones **activas** por nombre. Cada una trae `id`, `name`, `address`, `is_active` y `active_rooms_count` (habitaciones activas). `?include_inactive=true` agrega las cerradas, solo para el gerente (otro rol: 403) |
| `POST /api/locaciones` | 201 con la locación. `name` (máx. 80) y `address` (máx. 255) obligatorios; se guardan sin espacios sobrantes. Nombre repetido: 409 `location_name_unavailable` junto al campo `name` |
| `PATCH /api/locaciones/{id}` | 200 con la locación. Edición parcial de `name`, `address` e `is_active` (`false` desactiva, `true` reactiva). Otro hotel o inexistente: 404 |

- **Nombre único sin distinguir mayúsculas** por hotel: el índice único `locations_name_lower_uq (hotel_id, lower(name))` (migración `0004`, reemplaza a `UNIQUE (hotel_id, name)`) decide, así que dos peticiones simultáneas con el mismo nombre no pueden ganar las dos: una responde 409 (sin consulta previa que pueda perder la carrera).
- **Desactivar** se rechaza con 409 mientras haya **habitaciones activas** («Desactiva primero sus habitaciones», coherente con HU-07 para los tipos) o **personal de limpieza activo** asignado (el mensaje trae la cuenta). Los usuarios inactivos no cuentan. Reactivar siempre se puede; si no cambia nada, el PATCH no escribe ni audita.
- **Bitácora** (`entity_type = location`, solo los campos que cambian): `location_created`, `location_updated`, y `location_deactivated` / `location_reactivated` cuando el estado es lo único que cambió.
- Código: `application/locations`, `api/routers/locations.py`, `infrastructure/database/location_repository.py`. Las reglas de los campos viven en `LocationFieldRules`.

## Tipos de habitación (HU-07)

Lectura para el gerente y la recepcionista (módulo `room_types`: la recepción lo necesitará para la disponibilidad; limpieza no); escritura solo para el gerente (`configuration`). Sin `DELETE`. El departamento (HU-09) es un tipo con `category = apartment`: la categoría solo cambia la etiqueta, ninguna regla la consulta.

| Endpoint | Qué hace |
| --- | --- |
| `GET /api/tipos-habitacion` | Tipos **activos** por nombre, con `rooms_count` (habitaciones asignadas) y `active_rooms_count`. `?include_inactive=true` agrega los cerrados, solo para el gerente (otro rol: 403) |
| `POST /api/tipos-habitacion` | 201 con el tipo. Obligatorios: `name`, `included_capacity`, `max_capacity`, `base_price`. Opcionales: `category` (`room` por defecto o `apartment`), `description`, `extra_person_price` (0 por defecto) |
| `PATCH /api/tipos-habitacion/{id}` | 200 con el tipo. Edición parcial de todos los campos más `is_active`; `description: null` borra la descripción (un `null` en los demás campos cuenta como no enviado). Otro hotel o inexistente: 404 |

- **Importes en JSON.** `base_price` y `extra_person_price` son **cadenas decimales con 2 decimales** (`"850.00"`), nunca flotantes; en Python son `Decimal` (`numeric(10,2)` en la base de datos). Al recibirlos se aceptan cadenas o números, se rechazan más de 2 decimales y se normalizan a 2 (`"800"` y `"800.00"` son el mismo valor para la comparación y la bitácora). Esta es la convención para todos los importes de la API.
- **Validaciones (422, un mensaje junto al campo):** nombre obligatorio (máx. 80); capacidad incluida de 1 a 99; capacidad máxima no menor que la incluida (mensaje en `max_capacity`, también si solo se edita una de las dos) y de 99 como máximo; precios no negativos, de 2 decimales como máximo y hasta `99999999.99`; descripción de 1000 caracteres como máximo. La base de datos repite los CHECK (`max_capacity_min`, `base_price_non_negative`...).
- **Nombre único sin distinguir mayúsculas** por hotel: índice único `room_types_name_lower_uq (hotel_id, lower(name))` (migración `0005`); 409 `room_type_name_unavailable` junto al campo `name`, y el índice cubre la carrera.
- **Desactivar** se rechaza con 409 `room_type_has_active_rooms` mientras el tipo tenga habitaciones activas (HU-08). Un tipo con habitaciones solo inactivas sí se puede desactivar y conserva sus habitaciones. Reactivar siempre se puede.
- **Bitácora** (`entity_type = room_type`, solo los campos que cambian; los importes como texto de 2 decimales): `room_type_created`, `room_type_updated`, y `room_type_deactivated` / `room_type_reactivated` cuando el estado es lo único que cambió.
- Código: `application/room_types`, `api/routers/room_types.py`, `infrastructure/database/room_type_repository.py`. Las reglas de los campos viven en `RoomTypeFieldRules`.

## Temporadas y tarifas (HU-10)

Lectura para el gerente y la recepcionista (módulo `seasons`: la recepción cotiza; limpieza no); escritura solo para el gerente (`configuration`). Sin `DELETE`: una temporada se desactiva (`is_active = false`) porque las noches de las reservaciones recuerdan qué temporada las cobró.

| Endpoint | Qué hace |
| --- | --- |
| `GET /api/temporadas` | Temporadas **activas** ordenadas por fecha de inicio. `?include_inactive=true` agrega las cerradas, solo para el gerente (otro rol: 403) |
| `POST /api/temporadas` | 201. Obligatorios: `name`, `start_date`, `end_date`. Opcionales: `priority` (0 por defecto) y `rates`. Nace activa |
| `PATCH /api/temporadas/{id}` | 200. Edición parcial de `name`, `start_date`, `end_date`, `priority`, `rates` (si se envía, **reemplaza todas**) e `is_active`. Otro hotel o inexistente: 404 |
| `GET /api/tarifas/cotizacion` | Precio de cada noche de una estancia: `room_type_id`, `check_in`, `check_out`, `guests` (1 por defecto). No guarda nada; lo reutilizarán HU-12 y HU-13 |

- **Fechas inclusivas.** `start_date` y `end_date` son noches de la temporada; `end_date >= start_date` (422 junto a `end_date`). Una estancia es `[entrada, salida)`: la noche del día de salida no se cobra.
- **Precio por tipo.** `rates` es una lista `{room_type_id, price_per_night}` (decimal con 2 decimales, nunca flotante). Solo tipos **activos** del hotel (422 junto a `rates.<room_type_id>`; un tipo que ya tenía precio y se cerró después lo conserva al editar). **Un tipo sin precio en la temporada usa su precio base**; el precio base y el costo por persona extra viven en el tipo (HU-07) y no se duplican aquí.
- **Nombre único** sin distinguir mayúsculas (índice `seasons_name_lower_uq`, migración `0007`): 409 `season_name_unavailable` junto a `name`. Una temporada desactivada conserva su nombre.
- **Traslapes.** Se guardan igual. Cada temporada de la respuesta (crear, editar y listar) trae `overlapping_seasons: [{id, name, start_date, end_date, priority}]`: las **otras temporadas activas** cuyas fechas se cruzan con las suyas (solo fechas: dos temporadas pueden fijar precio a tipos distintos). Una temporada desactivada ni traslapa ni es traslapada.
- **Servicio de tarifas** (`domain/seasons/rates.py`, puro): `nightly_rate(room_type, seasons, night)` devuelve la temporada **activa** que cubre la noche (extremos incluidos) y tiene precio para el tipo, con la mayor `priority`; si no hay, el precio base. Empates: la de inicio más reciente y, después, la de menor `id`, así el resultado no depende del orden. `extra_person_cost(room_type, seasons, night)` devuelve hoy el `extra_person_price` del tipo (`season_rates` no tiene precio por persona extra); la firma ya recibe la noche y las temporadas para que el día que cambie no cambien quienes lo llaman. La consulta `QuoteStay` (`application/rates`) arma las noches de una estancia con él; `GET /api/tarifas/cotizacion` es su endpoint (`total` por noche = tarifa + personas extra × costo; `guests` no puede pasar de la capacidad máxima del tipo, 422 junto a `guests`).
- **Los cambios no tocan `reservation_room_nights`.** Ninguna operación de temporadas ni de tarifas escribe esa tabla: las reservaciones congelan su precio al crearse y un cambio de tarifa solo aplica a las nuevas.
- **Bitácora** (`entity_type = season`, solo los campos que cambian; `rates` viaja como `{room_type_id: precio}`): `season_created`, `season_updated`, y `season_deactivated` / `season_reactivated` cuando el estado es lo único que cambió.
- Código: `domain/seasons`, `application/seasons`, `application/rates`, `api/routers/seasons.py`, `api/routers/rates.py`, `infrastructure/database/season_repository.py`. Las reglas de los campos viven en `SeasonFieldRules`; la validación de importes (`validated_money`) se comparte con los tipos de habitación.

## Políticas del hotel (HU-11)

Lectura para el gerente y la recepcionista (módulo `policies`); escritura solo para el gerente (`configuration`). Viven en `hotel_settings` (una fila por hotel, creada con sus valores por defecto por `provision_hotel()`).

| Endpoint | Qué hace |
| --- | --- |
| `GET /api/politicas` | Las políticas del hotel y quién las cambió por última vez |
| `PUT /api/politicas` | Reemplaza **todas** (se envían todos los campos; falta uno: 422). Gerente |

- **Campos y reglas** (422 junto al campo): `deposit_percentage` de 0 a 100 con máximo 2 decimales (50 por defecto); `hold_hours` de 1 a 8760 (24); `reschedule_validity_value` de 1 a 999 y `reschedule_validity_unit` `day` o `month` (3 meses); `check_in_time` y `check_out_time` como `HH:MM` (15:00 y 12:00); `timezone` es un nombre IANA que se valida con `zoneinfo` (`America/Mexico_City`). La migración `0008` cambia el CHECK de `hold_hours` de `>= 0` a `> 0`.
- **Último cambio.** Cada cambio guarda `updated_by` y `updated_at`; la respuesta trae `updated_by: {id, full_name}` (vacío mientras nadie cambie los valores iniciales) y `updated_at`. Un `PUT` que no cambia nada no escribe, no audita y no mueve el «último cambio».
- **Aplican a las reservaciones nuevas.** Cada reservación guarda su propia copia del anticipo (`reservations.deposit_percentage`, ya existe): cambiar la política no altera las que existen (`test_changing_the_policies_does_not_alter_the_reservations_that_exist`).
- **Zona horaria.** Vive en `hotel_settings.timezone`, no en `hotels`; el rol `staysync_app` ya puede actualizar esa tabla y el aislamiento lo da RLS (política `tenant_isolation`): una consulta desde un hotel solo ve y cambia su fila. No hizo falta ningún permiso nuevo ni una función `SECURITY DEFINER`. `GET /api/auth/me` lee la zona en cada petición, así que `hotel_timezone` ya trae la nueva en la siguiente llamada. Las pruebas comprueban que desde un hotel no se puede escribir la zona de otro (`UPDATE … WHERE hotel_id = <otro>` afecta 0 filas) y que `staysync_app` sigue sin poder actualizar `hotels`.
- **Bitácora** (`entity_type = hotel_settings`, `entity_id` = el hotel): `policies_updated` con solo los campos que cambian (las horas como `HH:MM`).
- Código: `domain/policies`, `application/policies`, `api/routers/policies.py`, `infrastructure/database/policies_repository.py`. `GetPolicies` es la consulta que usarán HU-13 (anticipo y apartado) y los recordatorios.

## Cargos extra (HU-11)

Lectura para el gerente y la recepcionista (módulo `extra_charges`: la recepción aplica cargos); escritura solo para el gerente (`configuration`). Sin `DELETE`.

| Endpoint | Qué hace |
| --- | --- |
| `GET /api/cargos-extra` | Cargos **activos** por nombre. `?include_inactive=true` agrega los cerrados, solo para el gerente (otro rol: 403) |
| `POST /api/cargos-extra` | 201. `name` y `suggested_amount` (decimal ≥ 0, 0 por defecto). Nace activo y sin `system_code` |
| `PATCH /api/cargos-extra/{id}` | 200. Edición parcial de `name`, `suggested_amount` e `is_active`. Otro hotel o inexistente: 404 |

- **Respuesta.** `{id, name, suggested_amount, is_system, is_active}`; `is_system` es «tiene `system_code`». El código nunca se expone ni se puede cambiar.
- **Nombre único** sin distinguir mayúsculas (índice `extra_charge_types_name_lower_uq`, migración `0008`): 409 `extra_charge_name_unavailable` junto a `name`, y el índice cubre la carrera. Otro hotel puede repetirlo.
- **Cargos del sistema** (`system_code`): no se desactivan (409 `extra_charge_is_system`, «Los cargos del sistema no se pueden desactivar»). **Sí se pueden renombrar y cambiarles el monto**: el sistema los encuentra por su `system_code` (`late_checkout`…), nunca por el nombre, así que cada hotel puede llamarlos como quiera. Uno que ya estuviera inactivo se puede reactivar.
- **Catálogo inicial.** `provision_hotel()` crea Persona adicional (`additional_person`), Salida tardía (`late_checkout`), Mascota (`pet`) y Daños (`damages`), con monto 0, y las políticas por defecto; no hizo falta cambiar la función (la prueba `test_every_provisioned_hotel_gets_its_own_initial_catalog` lo comprueba por la API).
- **Bitácora** (`entity_type = extra_charge_type`, solo los campos que cambian): `extra_charge_created`, `extra_charge_updated`, y `extra_charge_deactivated` / `extra_charge_reactivated` cuando el estado es lo único que cambió.
- Código: `domain/extra_charges`, `application/extra_charges`, `api/routers/extra_charges.py`, `infrastructure/database/extra_charge_repository.py`.

## Habitaciones (HU-08)

Lectura para los tres roles (módulo `rooms`: limpieza trabaja habitación por habitación); escritura solo para el gerente (`configuration`). Sin `DELETE`.

| Endpoint | Qué hace |
| --- | --- |
| `GET /api/habitaciones` | Habitaciones **activas** ordenadas por locación y código (`9` antes que `10`). Filtros: `location_id`, `room_type_id`, `status`. `?include_inactive=true` agrega las cerradas, solo para el gerente (otro rol: 403) |
| `POST /api/habitaciones` | 201. Obligatorios: `code`, `location_id`, `room_type_id`. Opcional: `notes`. Nace `available` y activa; un `status` o `is_active` en el cuerpo se ignora |
| `PATCH /api/habitaciones/{id}` | 200. Edición parcial de `code`, `location_id`, `room_type_id`, `notes` (`null` las borra) e `is_active`. **No hay `status`**: el estado operativo cambia con check-in/out, limpieza y mantenimiento. Otro hotel o inexistente: 404 |

- **Respuesta.** `{id, code, location: {id, name}, room_type: {id, name, category}, status, is_active, notes}`. `room_type.category` (`room` o `apartment`) viaja aquí para que disponibilidad, calendario y detalle de la reservación etiqueten «Departamento» sin llamadas extra (HU-09).
- **Locación y tipo.** Deben ser del hotel y estar **activos** al crear, al cambiarlos y al reactivar la habitación: 422 junto a `location_id` / `room_type_id` (un registro de otro hotel se ve igual que uno inexistente).
- **Código único por locación sin distinguir mayúsculas:** índice único `rooms_code_lower_uq (location_id, lower(code))` (migración `0006`); 409 `room_code_unavailable` junto a `code`, y el índice cubre la carrera. El mismo código en otra locación sí se permite.
- **Reservaciones que retienen la habitación.** Una reservación la retiene si su estado sigue vivo (`ALIVE_RESERVATION_STATUSES`: `pending_deposit`, `confirmed`, `in_house`), su `reservation_rooms` no está liberado (`released_at` vacío) y su salida es **posterior a hoy** (hoy según la zona horaria del hotel; una estancia que termina hoy ya no retiene). `completed`, `cancelled` y `no_show` no cuentan.
- **409 `room_has_active_reservations`** al **desactivar** la habitación o al **cambiar su locación o su tipo** mientras algo la retiene (mensajes distintos, mismo código). `details` = `{"reservations": [{"id": 12, "folio": "R-0012"}]}`; la pantalla muestra los folios como enlaces a `/reservaciones/{id}`. Cambiar solo el código o las notas sí se puede.
- **Disponibilidad.** `RoomRepository.list_operable(location_id=None)` devuelve solo las habitaciones **activas** y es la consulta que usarán disponibilidad y calendario (HU-12): una inactiva nunca aparece. Desactivar una locación o un tipo exige antes desactivar sus habitaciones, así que una habitación activa siempre tiene locación y tipo activos.
- **Bitácora** (`entity_type = room`, solo los campos que cambian): `room_created`, `room_updated`, y `room_deactivated` / `room_reactivated` cuando el estado es lo único que cambió.
- Código: `application/rooms`, `api/routers/rooms.py`, `infrastructure/database/room_repository.py`. Las reglas de los campos viven en `RoomFieldRules`.

## Departamento (HU-09)

El departamento **no tiene endpoints propios**: es un tipo de habitación con `category = apartment` (HU-07) más su habitación (HU-08). Cómo registrarlo:

1. `POST /api/tipos-habitacion` con `"category": "apartment"` y su nombre, capacidad incluida, capacidad máxima y `base_price` (las temporadas, el anticipo y el costo por persona extra se manejan igual que en cualquier tipo).
2. `POST /api/habitaciones` con el `code` (su nombre, por ejemplo «Depto 1»), la locación y ese tipo.

- **La categoría solo cambia la etiqueta.** Ninguna regla de negocio la consulta (anticipo, temporadas, persona extra, check-in/out, limpieza, disponibilidad): cambiar la categoría de un tipo con habitaciones no se rechaza ni afecta nada. `tests/unit/test_category_is_only_a_label.py` recorre el código con `ast` y falla si algo compara la categoría, la filtra en una consulta o nombra `RoomCategory.ROOM` / `RoomCategory.APARTMENT` fuera de `domain/enums.py`; la categoría solo se copia, se guarda y se serializa.
- **La etiqueta viaja en la API.** `GET /api/habitaciones` trae `room_type.category` en cada habitación y `GET /api/tipos-habitacion` trae `category`, así que disponibilidad, calendario y detalle de la reservación muestran «Departamento» sin llamadas extra.
- Pruebas: `tests/integration/test_apartment_api.py`.

## Recuperar contraseña y activar cuenta (HU-02)

Tres rutas públicas (sin sesión; el hotel sale del correo o del enlace). Una sola pantalla del frontend atiende los dos enlaces: el de recuperación (`/restablecer`) y el de alta de HU-03 (`/activar-cuenta`).

| Endpoint | Qué hace |
| --- | --- |
| `POST /api/auth/password/forgot` `{email}` | **Siempre 202** con el mismo cuerpo, exista o no la cuenta. Solo si el usuario existe, está activo y su hotel está en `trial` o `active`: invalida los enlaces `password_reset` sin usar, crea uno nuevo (1 h) y encola el correo `password_reset` (enlace `{STAYSYNC_PUBLIC_APP_URL}/restablecer?token=…` en la variable secreta `reset_link`; el hotel es la marca del correo) |
| `GET /api/auth/password/token/{token}` | 200 `{purpose, hotel_name, user_full_name, email}`. Token desconocido: 404 `token_invalid`. Vencido, usado, usuario desactivado u hotel suspendido o cancelado: 410 `token_expired` («El enlace venció o ya se usó»), sin distinguir la causa |
| `POST /api/auth/password/reset` `{token, password}` | 204. Contraseña de 10 caracteres o más (`MIN_PASSWORD_LENGTH`, la misma del CLI; si no, 422 con mensaje en `password`). 404 / 410 igual que el GET |

- **Hotel antes del contexto.** El token se busca por su hash con `auth_find_token()` y el correo con `auth_find_user_by_email()` (`SECURITY DEFINER`); después se activa el hotel y todo lo demás son consultas normales con RLS (`AuthTokenResolver`, `RequestPasswordReset`).
- **Una sola transacción** al restablecer: marca `used_at` del token con un `UPDATE ... WHERE used_at IS NULL` (atómico: de dos envíos simultáneos solo uno gana), invalida los demás enlaces sin usar del usuario (de ambos propósitos), guarda el hash de la contraseña, cierra **todas** las sesiones (`RevokeAllSessions`), encola `password_changed` (fecha en la zona horaria del hotel) y registra `password_reset` o `account_activated` en la bitácora (sin token ni contraseña). Si algo falla, no queda nada.
- **Usuario pendiente de activar** que pide recuperar: recibe un enlace de recuperación. Al fijar la contraseña con él, la cuenta queda activada igual que con la invitación (sirve la misma operación), y los enlaces `account_setup` que tuviera dejan de servir.
- **Límite de solicitudes** (desviación menor de TEC-04): `forgot` reutiliza `LoginAttemptLimiter` con `scope = hotel` y una llave que no choca con ningún inicio de sesión (`forgot-password:` + SHA-256 del correo) en lugar de agregar un valor al enum `login_scope` (eso exigiría una migración). Cuenta **cada** solicitud, exista o no el correo: 5 por correo e IP cada 15 minutos y la sexta recibe 429. No bloquea el inicio de sesión de la cuenta.
- **Tiempo de respuesta.** Siempre se genera y se hashea un token y se consulta el correo; el caso positivo hace además unas escrituras en la base. No se equipara el tiempo exacto: el hash es SHA-256 (microsegundos) y no hay un costo caro que se omita.
- Código: `application/passwords`, `api/routers/passwords.py`, `infrastructure/database/auth_tokens.py`.

## Cambiar la contraseña desde Mi cuenta (HU-44)

`POST /api/auth/password/change` `{current_password, new_password}` (cualquier rol de hotel con sesión; 401 sin ella). 204 sin cuerpo.

- **Contraseña actual incorrecta**: 422 con `details: {"current_password": ["La contraseña actual no es correcta"]}`. Cuenta como intento fallido de `LoginAttemptLimiter` (ámbito `hotel`) con la llave propia `change-password:<id del usuario>` + IP: 5 intentos en 15 min y el sexto recibe 429 `too_many_attempts` (con `Retry-After`) **sin revisar la contraseña**. Se usó una llave distinta a la del login (decisión): equivocarse aquí no bloquea el inicio de sesión de la cuenta ni al revés, y no hace falta migración (mismo criterio que `forgot-password:`). El fallo se guarda en la transacción propia del limitador, aunque la petición se revierta; un cambio correcto borra los intentos de la llave.
- **Contraseña nueva**: menos de `MIN_PASSWORD_LENGTH` caracteres, 422 en `new_password`; igual a la actual, 422 «La nueva contraseña debe ser distinta de la actual».
- **Éxito**, en una sola transacción (`application/passwords/change_password.py`): nuevo hash, cierre de **todas las demás sesiones** del usuario (`RevokeAllSessions` con `except_session_id` = el `sid` de la sesión actual, que sigue funcionando con su access y su refresh token), correo `password_changed` en la cola y entrada `password_changed` en la bitácora (solo `other_sessions_closed`; sin contraseñas ni hashes).

## Calidad de código

```bash
cd backend
uv run ruff check && uv run ruff format --check   # lint y formato
uv run mypy src                                   # tipos (estricto)
```

## Base de datos multi-tenant

El esquema (31 tablas, 19 enums, 2 vistas, 6 funciones) está descrito en `docs/bdarchitecture.md`. Lo crea
la migración `0001_initial_schema`; `0002_login_attempts` agrega la tabla `login_attempts` y el enum `login_scope`; `0003_email_delivery` los datos de entrega de correos; `0004_location_name_case_insensitive` y `0005_room_type_name_case_insensitive` los índices únicos (sin distinguir mayúsculas) del nombre de las locaciones y de los tipos de habitación. Los modelos SQLAlchemy están en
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
  El login encuentra el hotel con `auth_find_user_by_email()`.
- **Alcance de hotel por petición (`HotelScope`).** Un solo lugar fija `app.hotel_id`: la dependencia
  `get_hotel_scope` (`api/dependencies.py`). Toma el hotel del claim `hid` del access token (`DecodeAccessToken`, sin consultar la base de datos), lo
  activa con `set_config(..., true)` y solo después se autentica la sesión. `auth_find_session()` sigue en la base de
  datos pero este flujo ya no la usa. Toda
  ruta que toque datos de un hotel depende de ella (a través de `get_authenticated_session`); para
  repositorios de datos del hotel usa `HotelScopedSession`. Un test recorre las rutas y falla si una (salvo
  `/api/health`, `/api/auth/login`, `/api/auth/refresh` y las tres rutas de `/api/auth/password`) no la usa. El login activa el hotel dentro de
  `LoginUser`, después de encontrarlo por correo, y el refresh dentro de `RefreshSession`, con el `hid` firmado. Para las sesiones de soporte, `get_hotel_scope` es el punto de extensión: resolver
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
la contraseña (mínimo 10 caracteres); para uso no interactivo define `STAYSYNC_MANAGER_PASSWORD`.

Para cargar datos de desarrollo (dos hoteles, gerente, recepcionista y limpieza en cada uno, y un
`super_admin` de la plataforma; es idempotente y usa el rol dueño):

```bash
docker compose exec backend staysync-seed-dev --yes
```

Imprime las cuentas y la contraseña de desarrollo. Nunca lo ejecutes en producción.

Luego se puede iniciar sesión:

```bash
curl -c cookies.txt -X POST http://localhost:8000/api/auth/login -H 'Content-Type: application/json' \
  -d '{"email": "recepcion@gorrion.staysync.dev", "password": "StaySync-Dev-2026"}'
curl http://localhost:8000/api/auth/me -H "Authorization: Bearer <access_token>"
curl -b cookies.txt -c cookies.txt -X POST http://localhost:8000/api/auth/refresh   # rota el refresh token
curl -b cookies.txt -X POST http://localhost:8000/api/auth/logout -H "Authorization: Bearer <access_token>"
```

## Correos (TEC-08)

Los procesos **solo encolan**; un worker aparte los envía. Así un fallo de Resend nunca revierte una reservación
y un correo no sale si la transacción de negocio se revierte.

**Encolar.** `SqlAlchemyEmailQueue(session).enqueue(NewEmail(...))` inserta en `email_notifications` con estado
`queued` en la sesión (transacción) del caso de uso, con el contexto del hotel activo (el `hotel_id` sale del valor por
defecto de la columna). `NewEmail` valida el destinatario (una sola dirección) y las variables que exige la plantilla
(`MissingTemplateVariablesError`). `template_data` es un objeto JSON plano con valores ya listos para mostrar
(fechas y montos formateados como texto). `scheduled_for` programa el envío (el recordatorio de llegada).

**Plantillas.** El registro `domain/emails/templates.py` indica, por cada `email_type` (y por cada correo de
plataforma), el asunto, la plantilla, las variables obligatorias y las **secretas** (`reset_link`, `setup_link`).
Las plantillas Jinja2 (HTML con autoescape + texto plano) están en `infrastructure/email/templates/`: un
`base.html` con tablas y estilos en línea (encabezado con el nombre del hotel, pie) y un archivo por tipo. El
remitente es `Nombre del hotel <STAYSYNC_EMAIL_FROM>`, con el nombre sin comillas, saltos de línea ni `<>`.

| Tipo | Variables |
| --- | --- |
| `reservation_confirmed` / `reservation_cancelled` | `guest_name`, `folio`, `check_in_date`, `check_out_date` |
| `arrival_reminder` | `guest_name`, `folio`, `check_in_date`, `location_name` |
| `reservation_changed` | `guest_name`, `folio`, `check_in_date`, `check_out_date`, `change_summary` |
| `reservation_rescheduled` | `guest_name`, `folio`, `previous_check_in_date`, `previous_check_out_date`, `check_in_date`, `check_out_date` |
| `payment_receipt` | `guest_name`, `folio`, `amount`, `payment_concept`, `payment_method`, `paid_at` |
| `password_reset` | `full_name`, `reset_link` (secreta), `expires_in_minutes` |
| `account_setup` | `full_name`, `role_name`, `setup_link` (secreta), `expires_in_hours` |
| `password_changed` | `full_name`, `changed_at` |
| `platform_account_setup` (plataforma) | `full_name`, `role_name`, `setup_link` (secreta), `expires_in_hours` |
| `platform_password_reset` (plataforma) | `full_name`, `reset_link` (secreta), `expires_in_minutes` |

**Worker.** `staysync-email-worker` (servicio `email-worker` de `compose.yml`, rol `staysync_app`) repite cada
`STAYSYNC_EMAIL_WORKER_INTERVAL_SECONDS`: obtiene los hoteles activos con `jobs_active_hotels()` y, para cada uno,
en su propia transacción y con el contexto del hotel fijado (nunca se filtra por `hotel_id` a mano), toma un lote de
correos vencidos con `FOR UPDATE SKIP LOCKED` (dos workers jamás envían el mismo), los genera, los envía y los
registra. Si falla un hotel, lo registra en el log y sigue con los demás. Termina con gracia con SIGTERM. Con
`--once` hace una sola pasada (pruebas o cron).

- **Éxito:** `sent`, `provider_message_id` y `sent_at`.
- **Fallo transitorio** (red, tiempo agotado, 429, 5xx, y 401/403 de configuración: clave inválida o revocada,
  dominio sin verificar, para dar tiempo a corregirla sin perder los correos): `attempt_count` +1 y `next_attempt_at` a 1, 5 y 25 minutos
  (base configurable); si falla otra vez después del tercer reintento, `failed` con `error_message` (máx. 500
  caracteres). Son 4 intentos como máximo.
- **Fallo permanente** (cualquier 4xx de Resend salvo 401, 403, 408, 429 y 409 `concurrent_idempotent_requests`; o una
  plantilla que no se puede generar): `failed` de inmediato.
- Cada petición a Resend lleva `Idempotency-Key: email-<hotel_id>-<id>-<intento>`: si el proceso muere después de que
  Resend aceptó el correo pero antes del commit, el reenvío no duplica el mensaje.
- Al quedar `sent` o `failed` se borran de `template_data` las variables secretas.

**Envío.** `STAYSYNC_RESEND_API_KEY` vacía: `ConsoleEmailSender` escribe el correo completo (incluidos enlaces) en el log
del worker y devuelve un id falso; es solo para desarrollo. Con clave: `ResendEmailSender` (`POST
https://api.resend.com/emails`). Probar en desarrollo (necesita el rol dueño, igual que `staysync-seed-dev`):

```bash
docker compose exec backend staysync-seed-dev --yes
docker compose exec backend staysync-send-test-email --hotel real-del-gorrion --to ana@example.com --yes
docker compose logs -f email-worker
```

**Correos del equipo de StaySync.** `PlatformEmailService.send(PlatformEmailType, destinatario, datos, actor)` envía
directo (sin cola) con "StaySync" como remitente y registra `email_sent` en `platform_audit_logs` (destinatario, tipo
y id del proveedor; nunca el enlace). Sin uso todavía: lo usarán las invitaciones y la recuperación del panel (HU-35 y HU-37).

## Tareas programadas (TEC-10)

`staysync-scheduler` (servicio `scheduler` de `compose.yml`, rol `staysync_app`, mismas variables que `email-worker`)
ejecuta las tareas automáticas con APScheduler 3.11 (`AsyncIOScheduler`, almacén en memoria; la 4.x sigue en
pre-lanzamiento y su autor desaconseja usarla en producción).

- **Una sola instancia activa.** Cada proceso abre una conexión dedicada y pide `pg_try_advisory_lock(0x5354415953434844)`
  (los bytes ASCII de «STAYSCHD»; constante `SCHEDULER_ADVISORY_LOCK_KEY`, nunca la reutilices para otro candado). Quien
  lo obtiene ejecuta las tareas; los demás registran en el log que esperan y reintentan cada
  `STAYSYNC_SCHEDULER_LEADERSHIP_CHECK_INTERVAL_SECONDS` (15 s). Si la instancia activa muere, PostgreSQL libera el
  candado con su sesión y otra toma el relevo. Si la conexión se pierde, la instancia pausa sus tareas hasta recuperarlo.
- **Una tarea, un hotel a la vez.** `PerHotelJobRunner` (application) obtiene los hoteles con `jobs_active_hotels()`
  (solo `trial` y `active`: los suspendidos y cancelados no se procesan) y llama a la tarea por cada uno; el alcance
  por hotel (`hotel_transaction`) abre su propia transacción y fija `app.hotel_id` para el RLS. Si un hotel falla se
  registra en el log (con su traza), su transacción se revierte y se sigue con los demás. Las tareas nuevas se
  agregan como un `ScheduledJob` en `cli/scheduler.py` apoyado en ese runner.
- **Tareas.** Vencimiento de apartados (`ExpireHoldsOfActiveHotels`, HU-14) cada
  `STAYSYNC_SCHEDULER_HOLD_EXPIRATION_INTERVAL_SECONDS` (300 s): `max_instances=1` y `coalesce=True`, así que una
  pasada lenta nunca se solapa con la siguiente. Es idempotente (`FOR UPDATE SKIP LOCKED`; repetirla no encuentra
  nada) y su bitácora queda con autor «Sistema» (`user_id` y `platform_user_id` nulos).
- **Apagado.** SIGTERM o SIGINT pausan las tareas, esperan las que están en curso y liberan el candado.
- El worker de correos conserva su propio ciclo (`email-worker`), pero ahora recorre los hoteles con el mismo
  `PerHotelJobRunner`. `staysync-expire-holds [--hotel-id N]` sigue sirviendo para una pasada manual.

```bash
docker compose logs -f scheduler
docker compose up -d --scale scheduler=2   # la segunda réplica queda en espera
```

## Tiempo real (TEC-13)

Las pantallas abiertas se actualizan solas con un canal de eventos del servidor (SSE) por hotel.

### Canal `GET /api/eventos`

- Requiere sesión (`Authorization: Bearer`, 401 sin ella). **No es `EventSource`**: ese API del navegador no
  manda encabezados, y la sesión de la app es un token de acceso en `Authorization` (nunca va en la URL,
  porque quedaría en los registros de acceso y del proxy). El frontend lee el canal con `fetch` en streaming.
- Responde `Content-Type: text/event-stream` con `Cache-Control: no-cache` y `X-Accel-Buffering: no`. El
  `nginx` del frontend tiene un `location = /api/eventos` sin buffering y con `proxy_read_timeout 1h`.
- Cada evento lleva `id`, `event` y `data` (una línea de JSON). Los comentarios `: connected` (al abrir) y
  `: ping` (latido cada 25 s, configurable con `STAYSYNC_REALTIME_HEARTBEAT_INTERVAL_SECONDS`) los ignoran
  los clientes.
- El stream termina cuando vence el token de acceso (15 min): el cliente reconecta con el token renovado, así
  que una sesión revocada o vencida no sigue escuchando. También termina si el listener del proceso pierde su
  conexión (pudo perder eventos): el cliente reconecta y vuelve a consultar todo.
- Cada usuario recibe solo los eventos de su hotel. El personal de limpieza recibe solo los que mencionan su
  locación (`users.location_id`) en `location_ids`; los eventos sin locación (por ejemplo `reservation.changed`)
  no le llegan.

### Eventos y payload

`data` de cada evento (el cliente vuelve a consultar la API; no viajan entidades completas):

```json
{
  "id": "e3b0c44298fc1c149afbf4c8996fb924",
  "type": "room.status_changed",
  "hotel_id": 1,
  "location_ids": [3],
  "entity_id": 12,
  "data": {"status": "dirty", "room_id": 12},
  "truncated": false
}
```

| `type` | `entity_id` | `data` | `location_ids` | Lo emiten |
|---|---|---|---|---|
| `reservation.changed` | reservación | `status` (si se conoce) | vacío | crear, modificar, reprogramar, cancelar, no-show, regresar estado, pagos, cargos, check-in y check-out |
| `room.status_changed` | habitación | `status`, `room_id` | locación de la habitación | check-in (ocupada), check-out (sucia), regresar una reservación de «En estancia», desactivar, reactivar o mover de locación una habitación (HU-24) iniciar o terminar la limpieza (HU-27) y reportar o cerrar una falla que bloquea la habitación (HU-28) |
| `cleaning_task.changed` | tarea de limpieza | `status`, `room_id` | locación de la habitación | check-out (tarea `pending` nueva), asignar o reasignar (HU-25), tomar (HU-26) e iniciar o terminar (HU-27) |
| `maintenance_report.changed` | reporte de falla | `status`, `room_id` | locación de la habitación | reportar, pasar a «En proceso» y cerrar (HU-28) |
| `notification.created` | aviso | vacío | vacío: solo le llega a su destinatario | asignar una tarea (HU-25), check-out con habitación sucia y reportar una falla (HU-28) |

`truncated: true` indica que el payload se redujo (sin `data` ni `location_ids`) para respetar el límite de
8000 bytes de `NOTIFY`; el personal lo recibe y limpieza no.

### Cómo funciona

1. **Publicar** (`PostgresRealtimeEventPublisher`): los casos de uso devuelven sus eventos y el router los
   publica con `pg_notify('staysync_events', json)` **dentro de la transacción de la petición**. PostgreSQL
   entrega el NOTIFY solo al hacer commit y lo descarta en un rollback, así que una pantalla nunca se entera
   de un cambio que no ocurrió ni se pierde uno que sí (no hay ventana entre el commit y una segunda
   conexión). El publicador completa `location_ids` de los eventos de habitación leyendo `rooms`.
2. **Escuchar** (`PostgresEventListener`): un solo listener por proceso, con una conexión asyncpg dedicada
   (`LISTEN staysync_events`) que arranca en el `lifespan`. No lee tablas, por eso usa el rol de la API
   (`STAYSYNC_DATABASE_URL`, `staysync_app`). Si la conexión cae (o deja de contestar su `SELECT 1` cada 30 s)
   termina los streams del proceso y reconecta con espera creciente (1 s a 30 s). Varios procesos de la API
   reciben cada NOTIFY.
3. **Repartir** (`EventHub`): una `asyncio.Queue` por conexión SSE, con el filtro por hotel, por locación y por
   destinatario (`RealtimeAudience`). Una conexión lenta pierde sus eventos más viejos, no los nuevos.

Para cerrar limpio, uvicorn corre con `--timeout-graceful-shutdown 10` (los streams abiertos no frenan el apagado).

### Frontend

`RealtimeProvider` (en el shell autenticado) abre el canal, invalida las consultas por evento
(`shared/realtime/query-invalidation.ts`), reintenta con espera exponencial (1 s a 30 s, con jitter) y, mientras
el canal está caído, las pantallas hacen polling cada 30 s (`useFallbackPolling`). Sin internet
(`navigator.onLine`) se muestra el aviso «Sin conexión: no se pueden hacer cambios» y los botones que guardan
(`Button type="submit"` o `requiresConnection`) se deshabilitan.

## Notificaciones push (TEC-09)

Los avisos al personal (`staff_notifications`) llegan también al celular, aunque la app esté cerrada, con Web Push (`pywebpush`).

| Ruta (los tres roles) | Qué hace |
| --- | --- |
| `GET /api/push/clave-publica` | `{"public_key": "..."}`; `null` si el servidor no tiene claves |
| `POST /api/push/suscripciones` | Registra el dispositivo: `{"endpoint", "keys": {"p256dh", "auth"}}` → 204. Repetirla actualiza la fila |
| `DELETE /api/push/suscripciones` | Borra la propia: `{"endpoint"}` → 204, exista o no |

- **Activarlas en desarrollo:** `uv run staysync-generate-vapid-keys` imprime las tres variables; cópialas a `backend/.env` y reinicia la API. La clave privada es un secreto: no la subas.
- **Envío:** después del commit, en segundo plano y con un reintento; `push_sent_at` queda lleno si salió a al menos un dispositivo. Un 404 o 410 borra la suscripción. El endpoint nunca se escribe en el log.
- **Qué abre cada aviso:** tarea asignada → `/mis-tareas/{id}`; habitación sucia → `/pendientes`; falla reportada → `/mantenimiento/{id}`. La regla es `notification_path`, la misma de la lista.
- **HTTPS:** los navegadores solo permiten el push en HTTPS o en `localhost`. Desde un celular no se puede probar contra la IP de tu computadora. En iPhone, además, la app debe estar agregada a la pantalla de inicio.
- **Pruebas:** `tests/conftest.py` vacía las claves, así que ninguna prueba envía un push real; se sustituye `get_push_sender`.

## Notificaciones del usuario (HU-46)

Cada usuario lee sus propios avisos (`staff_notifications`), sea cual sea su rol.

| Ruta (los tres roles) | Qué hace |
| --- | --- |
| `GET /api/notificaciones?page&page_size` | Los avisos del usuario, el más reciente primero, con `path` (la pantalla que abre), `total` y `unread_count` (de toda la bandeja) |
| `POST /api/notificaciones/{id}/leida` | 204. Repetirla conserva la primera hora de lectura; un aviso ajeno o inexistente responde 404 |
| `POST /api/notificaciones/leidas` | 204. Marca todas las del usuario |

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

### Pruebas en paralelo (pytest-xdist)

```bash
cd backend
uv run pytest -n auto -m "not perf"   # suite en paralelo (un worker por núcleo)
uv run pytest -m perf                 # pruebas de tiempo, siempre en serie y al final
```

- **Una base por worker.** Con xdist, el worker `gwN` usa `<base>_gwN` (p. ej. `staysync_test_gw0`) en lugar de `staysync_test`. La
  primera vez en cada corrida, un worker migra la plantilla `<base>_template` (los roles `staysync_app` y `staysync_platform`, sus
  contraseñas y las extensiones son del clúster o viajan en la plantilla, así que se crean una sola vez) y cada worker recrea su base con
  `CREATE DATABASE … TEMPLATE`, todo bajo un `pg_advisory_lock` para que nadie lea la plantilla mientras se copia. El código está en
  `tests/integration/database_provisioning.py`. Los advisory locks y `FOR UPDATE` son por base de datos, así que las pruebas de
  concurrencia no se estorban entre workers.
- **Sin xdist** (`uv run pytest` o `-n 0`) todo sigue igual: se usa la base `staysync_test` de las variables `STAYSYNC_*DATABASE_URL`.
  `addopts` no lleva `-n` para poder depurar con `--pdb` o un solo proceso.
- **Marcador `perf`.** Las pruebas con presupuesto de tiempo (p. ej. disponibilidad con 30 habitaciones y 60 días) se marcan con
  `@pytest.mark.perf`; con la CPU saturada por los workers dejan de ser confiables, por eso se excluyen del paralelo y se corren aparte.
- Las bases `<base>_gwN` y `<base>_template` quedan en el servidor al terminar; se recrean en la siguiente corrida.

> La base `staysync_test` se crea al inicializar el volumen de PostgreSQL por primera vez. Si el volumen
> ya existía, créala con `docker compose exec db createdb -U staysync staysync_test`.

## Migraciones

Las migraciones están en `src/backend/infrastructure/database/migrations`. En Docker se aplican solas al
arrancar. En desarrollo: `uv run staysync-migrate`, o con Alembic directamente
(`uv run alembic upgrade head`, `uv run alembic downgrade base`) usando `alembic.ini`.

> La migración inicial (`0001_initial_schema`) reemplazó a la anterior (solo `users`, `user_sessions` y
> `locations`). Si tu volumen de desarrollo tiene el esquema viejo, recréalo (se pierden solo datos de
> desarrollo; pregúntale antes al responsable del proyecto): `docker compose down -v && docker compose up --build`.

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
