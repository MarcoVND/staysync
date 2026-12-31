# StaySync — Diccionario de datos

12 de diciembre de 2026 · Marco Antonio de Jesús Vázquez Noriega · Esquema v2 (multi-tenant)

## Introducción y convenciones

La base de datos de StaySync tiene 31 tablas, 19 tipos enumerados y 2 vistas en PostgreSQL 16, normalizada a tercera forma normal (3FN). Cubre los requerimientos RF-01 a RF-52 del Project Blueprint v2.0. El código fuente está en `staysync.dbml` (para dbdiagram) y `staysync_constraints.sql` (restricciones, aislamiento por hotel, vistas y permisos).

Desde el esquema v2, StaySync es **multi-tenant**: una sola instancia (web, api y base de datos) atiende a varios hoteles, y cada fila pertenece a un hotel por medio de `hotel_id`. El Hotel Real del Gorrión es el primer hotel registrado. El equipo de StaySync, proveedor del SaaS, administra la plataforma desde un panel propio con usuarios que no pertenecen a ningún hotel.

| Convención | Regla |
| --- | --- |
| Nombres | Tablas y columnas en inglés, `snake_case`; tablas en plural |
| Llave primaria | `id bigint` autoincremental, salvo `season_rates` (llave compuesta) y `hotel_settings` (`hotel_id`, una fila por hotel) |
| Hotel (tenant) | Todas las tablas salvo `hotels`, las cuatro `platform_*` y `login_attempts` tienen `hotel_id bigint NOT NULL`. Por brevedad, esa columna no se repite en el diccionario de cada tabla |
| Llaves foráneas | `<tabla_en_singular>_id`, por ejemplo `room_id`, `guest_id`. Entre tablas del mismo hotel son compuestas: `(hotel_id, room_id) → rooms (hotel_id, id)` |
| Valores únicos | Los nombres, folios y números de comprobante son únicos **dentro del hotel**; dos hoteles pueden tener el folio `R-0001` |
| Dinero | `numeric(10,2)` en pesos mexicanos (MXN) |
| Fechas de estancia | `date`; rango `[entrada, salida)`: la noche del día de salida no se cobra |
| Momentos | `timestamptz` (con zona horaria) |
| Borrado | Usuarios, locaciones, tipos, habitaciones y catálogos no se borran: se desactivan con `is_active = false`. Un hotel no se borra: se suspende o se cancela con `hotels.status` |
| Auditoría | `created_at` y `updated_at` en las tablas que se editan |

**Criterio de normalización.** Los datos que se pueden calcular no se guardan: el total de la estancia, el anticipo requerido, el saldo y el efectivo esperado del corte salen de las vistas. Hay cuatro excepciones deliberadas. Tres son fotos históricas, no duplicados: el precio de cada noche (`reservation_room_nights`), el porcentaje de anticipo de cada reservación y el `jsonb` de la bitácora. La cuarta es `hotel_id` en las tablas hijas: se podría deducir del registro padre, pero tenerlo en cada fila permite que la base de datos filtre por hotel sin uniones y que las llaves compuestas impidan mezclar hoteles.

**Columnas de los diccionarios.** *Nulo* = la columna admite valor vacío. *Llave / default* = PK (llave primaria), FK (llave foránea), UQ (valor único) o el valor por defecto.

## Tipos enumerados

Los 19 enums fijan los valores válidos de estados y categorías cerradas; un valor fuera de la lista es rechazado por la base de datos.

| Enum | Valores (significado) | Usado en |
| --- | --- | --- |
| `platform_role` | `super_admin` (administrador de StaySync), `support` (soporte de StaySync) | `platform_users.role` |
| `hotel_status` | `trial` (prueba), `active` (activo), `suspended` (suspendido, no inicia sesión), `cancelled` (dio de baja el servicio) | `hotels.status` |
| `user_role` | `manager` (Gerente), `receptionist` (Recepcionista), `housekeeping` (Personal de limpieza) | `users.role` |
| `auth_token_purpose` | `password_reset` (recuperar contraseña), `account_setup` (definir contraseña al dar de alta) | `auth_tokens.purpose`, `platform_auth_tokens.purpose` |
| `room_category` | `room` (habitación), `apartment` (departamento) | `room_types.category` |
| `room_status` | `available` (Disponible), `occupied` (Ocupada), `dirty` (Sucia), `cleaning` (En limpieza), `out_of_service` (Fuera de servicio) | `rooms.status` |
| `validity_unit` | `day`, `month` | `hotel_settings.reschedule_validity_unit` |
| `reservation_status` | `pending_deposit` (Pendiente de anticipo), `confirmed` (Confirmada), `in_house` (En estancia), `completed` (Finalizada), `cancelled` (Cancelada), `no_show` (No-show) | `reservations.status`, `reservation_status_history` |
| `cancellation_type` | `hold_expired` (venció el apartado), `guest_request` (a petición del huésped) | `reservations.cancellation_type` |
| `reservation_source` | `phone` (teléfono), `message` (mensaje), `walk_in` (en persona) | `reservations.source` |
| `id_document_type` | `ine`, `passport`, `driver_license`, `other` | `reservations.id_document_type` |
| `payment_concept` | `deposit` (anticipo), `balance` (saldo de hospedaje en check-in), `settlement` (liquidación en check-out) | `payments.concept` |
| `payment_method` | `cash` (efectivo), `transfer` (transferencia), `card_terminal` (terminal) | `payment_lines.method` |
| `cleaning_task_status` | `pending` (sin responsable), `assigned` (asignada o tomada), `in_progress` (en limpieza), `done` (terminada), `cancelled` | `cleaning_tasks.status` |
| `maintenance_status` | `open`, `in_progress`, `closed` | `maintenance_reports.status` |
| `email_type` | `reservation_confirmed`, `arrival_reminder`, `reservation_changed`, `reservation_rescheduled`, `reservation_cancelled`, `payment_receipt`, `password_reset`, `account_setup`, `password_changed` | `email_notifications.type` |
| `email_status` | `queued` (en cola), `sent` (enviado), `failed` (falló) | `email_notifications.status` |
| `staff_notification_type` | `room_dirty` (habitación sucia), `task_assigned` (tarea asignada), `maintenance_reported` (falla reportada) | `staff_notifications.type` |
| `login_scope` | `hotel` (inicio de sesión de la app de los hoteles), `platform` (inicio de sesión del panel de StaySync) | `login_attempts.scope` |

## Plataforma · Multi-tenant

Seis tablas sostienen el modelo SaaS: una registra a los hoteles clientes, cuatro al equipo de StaySync que los administra y una (`login_attempts`) limita los intentos fallidos de inicio de sesión de ambos lados. El aislamiento entre hoteles lo garantiza la base de datos en tres capas, para que un error en la API no pueda mostrar datos de otro hotel.

### Tipos de usuario

| Tipo | Rol | Tabla | Pertenece a | Qué puede hacer |
| --- | --- | --- | --- | --- |
| Equipo de StaySync | `super_admin` | `platform_users` | Ningún hotel | Dar de alta, suspender, reactivar y cancelar hoteles; invitar al primer gerente; gestionar al equipo de StaySync; todo lo que hace soporte |
| Equipo de StaySync | `support` | `platform_users` | Ningún hotel | Consultar la lista de hoteles; entrar en modo lectura a los datos de un hotel para dar soporte; reenviar la invitación al gerente |
| Personal del hotel | `manager` | `users` | Un hotel | Todo dentro de su hotel (Blueprint: Gerente) |
| Personal del hotel | `receptionist` | `users` | Un hotel | Reservaciones, check-in/out, cobros y caja (Blueprint: Recepcionista) |
| Personal del hotel | `housekeeping` | `users` | Un hotel y una locación | Limpieza y reportes de fallas (Blueprint: Personal de limpieza) |

El equipo de StaySync y el personal de los hoteles tienen tablas, inicio de sesión y rol de base de datos separados. Así, una falla en la app de los hoteles no expone las cuentas con acceso a todos los hoteles, y un mismo correo puede existir en ambos lados sin conflicto. Qué acción permite cada rol de plataforma (`super_admin` o `support`) lo valida la API del panel; la base de datos garantiza que el panel solo lea los datos de un hotel a la vez y solo escriba lo indispensable.

### hotels

**Función:** registra cada hotel cliente del SaaS (el *tenant*). Todo lo demás cuelga de él. Un hotel con varias sedes, como el Gorrión, es un solo registro con varias `locations`. Un `super_admin` lo da de alta desde el panel con la función `provision_hotel()`, que también crea sus políticas y su catálogo de cargos. La API de los hoteles solo puede leer el registro de su propio hotel; el panel ve todos y cambia su estado.

| Columna | Tipo | Nulo | Llave / default | Descripción |
| --- | --- | --- | --- | --- |
| `id` | bigint | No | PK | Identificador; es el `hotel_id` de todas las demás tablas |
| `name` | varchar(120) | No |  | Nombre comercial que ven el personal y los huéspedes |
| `slug` | varchar(60) | No | UQ | Identificador para URL o subdominio, solo minúsculas, números y guiones (`real-del-gorrion`) |
| `contact_email` | varchar(160) | Sí |  | Contacto administrativo con Kalypcode |
| `contact_phone` | varchar(30) | Sí |  | Teléfono de contacto |
| `status` | hotel_status | No | active | Prueba, activo, suspendido o cancelado; suspendido o cancelado no inicia sesión |
| `created_at` / `updated_at` | timestamptz | No | now() | Alta y última modificación |

### platform_users

**Función:** guarda a cada miembro del equipo de StaySync que administra la plataforma y su rol de plataforma. No tiene `hotel_id`: no pertenece a ningún hotel. Como estas cuentas pueden entrar a cualquier hotel, el segundo factor (TOTP) es obligatorio para `super_admin` y recomendado para `support`; lo exige la API, no la base. El primer `super_admin` se crea con un comando de la API; los demás los invita un `super_admin` desde el panel.

| Columna | Tipo | Nulo | Llave / default | Descripción |
| --- | --- | --- | --- | --- |
| `id` | bigint | No | PK | Identificador |
| `full_name` | varchar(120) | No |  | Nombre completo |
| `email` | varchar(160) | No | UQ (sin distinguir mayúsculas) | Correo para iniciar sesión en el panel; independiente de `users` |
| `password_hash` | varchar(255) | Sí |  | Hash de la contraseña; vacío hasta que la define con su enlace de alta |
| `role` | platform_role | No |  | `super_admin` o `support` |
| `mfa_enabled` | boolean | No | false | `true` = pide código TOTP al iniciar sesión |
| `totp_secret` | varchar(255) | Sí |  | Secreto TOTP cifrado por la API; obligatorio si `mfa_enabled`. Con `mfa_enabled = false` es una configuración que aún no se confirma |
| `totp_last_timecode` | bigint | Sí |  | Intervalo de 30 s del último código aceptado: un código no sirve dos veces |
| `is_active` | boolean | No | true | `false` = desactivado: no inicia sesión |
| `last_login_at` | timestamptz | Sí |  | Último inicio de sesión |
| `created_at` / `updated_at` | timestamptz | No | now() | Alta y última modificación |

### platform_sessions

**Función:** sesiones abiertas en el panel de administración, por dispositivo. Expiran tras 30 minutos de inactividad (las de los hoteles, tras 8 horas) y, como máximo, a las 12 horas. `refresh_token_hash` guarda el SHA-256 del refresh token **vigente**: cada renovación lo reemplaza (rotación); si llega un refresh token anterior, se revoca la sesión completa.

| Columna | Tipo | Nulo | Llave / default | Descripción |
| --- | --- | --- | --- | --- |
| `id` | bigint | No | PK | Identificador |
| `platform_user_id` | bigint | No | FK → platform_users (cascada) | Dueño de la sesión |
| `refresh_token_hash` | varchar(255) | No | UQ | Hash del token de renovación |
| `user_agent` | varchar(255) | Sí |  | Navegador o dispositivo |
| `ip_address` | inet | Sí |  | IP de origen |
| `created_at` | timestamptz | No | now() | Inicio de la sesión |
| `last_activity_at` | timestamptz | No | now() | Última actividad |
| `expires_at` | timestamptz | No |  | Vencimiento absoluto |
| `revoked_at` | timestamptz | Sí |  | Momento en que se cerró a la fuerza |

### platform_auth_tokens

**Función:** enlaces de un solo uso del equipo de StaySync: definir contraseña al ser invitado y recuperarla. Solo se guarda el hash.

| Columna | Tipo | Nulo | Llave / default | Descripción |
| --- | --- | --- | --- | --- |
| `id` | bigint | No | PK | Identificador |
| `platform_user_id` | bigint | No | FK → platform_users (cascada) | Miembro al que pertenece el enlace |
| `purpose` | auth_token_purpose | No |  | Recuperación o alta |
| `token_hash` | varchar(255) | No | UQ | Hash del token del enlace |
| `expires_at` | timestamptz | No |  | Vencimiento del enlace |
| `used_at` | timestamptz | Sí |  | Momento de uso; si tiene valor ya no sirve |
| `created_at` | timestamptz | No | now() | Emisión |

### platform_audit_logs

**Función:** bitácora de todo lo que hace el equipo de StaySync: altas, suspensiones y cancelaciones de hoteles, invitaciones de gerentes, cambios en el equipo y cada entrada de soporte a un hotel. El panel puede agregar registros, pero no editarlos ni borrarlos. Las entradas de soporte se registran también en `audit_logs` del hotel, para que el gerente vea quién de StaySync entró y qué hizo.

| Columna | Tipo | Nulo | Llave / default | Descripción |
| --- | --- | --- | --- | --- |
| `id` | bigint | No | PK | Identificador |
| `platform_user_id` | bigint | Sí | FK → platform_users | Autor; vacío = acción automática de la plataforma |
| `hotel_id` | bigint | Sí | FK → hotels | Hotel afectado, si aplica |
| `action` | varchar(60) | No |  | `hotel_created`, `hotel_suspended`, `hotel_reactivated`, `hotel_cancelled`, `manager_invited`, `support_access`, `platform_user_created`, etc. |
| `entity_type` | varchar(60) | No |  | Tipo de registro afectado (`hotel`, `platform_user`, `user`...) |
| `entity_id` | bigint | Sí |  | Id del registro afectado |
| `old_values` / `new_values` | jsonb | Sí |  | Valores antes y después del cambio |
| `ip_address` | inet | Sí |  | IP de origen |
| `created_at` | timestamptz | No | now() | Momento de la operación |

### login_attempts

**Función:** intentos fallidos de inicio de sesión, para limitar la fuerza bruta: máximo 5 por correo e IP cada 15 minutos (configurable); el sexto recibe 429 con los minutos de espera. Los guarda PostgreSQL, y no la memoria de cada proceso de la API, para que el límite sea el mismo con varios procesos. Un inicio de sesión correcto borra los intentos de esa llave (`scope`, correo, IP) y cada inserción borra los de más de 24 horas, así la tabla se limpia sola. **No tiene `hotel_id` ni RLS** porque, al iniciar sesión, el hotel aún no se conoce (el correo puede incluso no existir) y la misma tabla sirve al panel de StaySync; no contiene datos de ningún hotel. Los roles `staysync_app` y `staysync_platform` solo pueden consultar, insertar y borrar. **Satisface:** RF-01; HU-01, HU-34; TEC-04.

| Columna | Tipo | Nulo | Llave / default | Descripción |
| --- | --- | --- | --- | --- |
| `id` | bigint | No | PK | Identificador |
| `scope` | login_scope | No |  | Qué inicio de sesión intentaron: `hotel` o `platform` |
| `email` | varchar(160) | No |  | Correo escrito, sin espacios y en minúsculas; puede no existir |
| `ip_address` | inet | Sí |  | IP de origen |
| `attempted_at` | timestamptz | No | now() | Momento del intento |

La solicitud de «olvidé mi contraseña» (HU-02) usa la misma tabla con `scope = hotel` y, en `email`, la llave `forgot-password:` seguida del SHA-256 del correo: cuenta cada solicitud (exista o no la cuenta) y no se confunde con los intentos de inicio de sesión.

El índice `ix_login_attempts_key (scope, lower(email), ip_address, attempted_at)` sirve a la consulta del límite.

### Cómo se aíslan los hoteles

| Capa | Mecanismo | Qué impide |
| --- | --- | --- |
| 1. Llaves compuestas | Las FKs entre tablas del mismo hotel incluyen `hotel_id`: `(hotel_id, guest_id) → guests (hotel_id, id)`. Cada tabla referenciada tiene un índice único `(hotel_id, id)` | Que una reservación del hotel A apunte a un huésped, habitación o usuario del hotel B, aunque la API tenga un error |
| 2. Row-Level Security (RLS) | Cada tabla tiene la política `tenant_isolation`: solo se ven y se escriben filas con `hotel_id = app_current_hotel_id()` | Que una consulta sin `WHERE hotel_id` devuelva datos de otros hoteles. Sin hotel en la sesión, las tablas se ven vacías |
| 3. Roles de base de datos separados | La API de los hoteles se conecta como `staysync_app`: no puede modificar `hotels`, ejecutar `provision_hotel()` ni leer las tablas `platform_*`. El panel de StaySync se conecta como `staysync_platform`: ve todos los hoteles y cambia su estado, pero dentro de un hotel solo lee, salvo invitar al gerente (`users`, `auth_tokens`, `email_notifications`) y escribir en `audit_logs`. Ninguno es dueño de las tablas ni superusuario. Ambos pueden consultar, insertar y borrar en `login_attempts`, que no es de ningún hotel | Que la API de los hoteles salte el RLS, toque hoteles o vea al equipo de StaySync, y que el soporte modifique reservaciones, pagos o configuración de un cliente |

**Soporte a un hotel.** Para ver los datos de un hotel, el panel usa el mismo mecanismo que la API: fija `app.hotel_id` del hotel en la transacción. Sin ese valor, `staysync_platform` también ve vacías las tablas del hotel, así que el soporte solo puede consultar un hotel a la vez. La API del panel registra cada entrada (`support_access`) en `platform_audit_logs` y en `audit_logs` del hotel.

**Contexto por petición.** La API obtiene el `hotel_id` del token de acceso (JWT) y, al inicio de cada transacción, ejecuta `SELECT set_config('app.hotel_id', '<id>', true)`. El valor dura solo esa transacción, así una conexión reutilizada del pool nunca conserva el hotel de otra petición. Además, `hotel_id` tiene como valor por defecto `app_current_hotel_id()`: al insertar, la API no necesita enviarlo.

**Zona horaria del hotel.** Vive en `hotel_settings.timezone`, no en `hotels`. `staysync_app` no puede modificar `hotels`, pero sí actualizar `hotel_settings` (tabla de hotel con RLS), así que el gerente cambia la zona de su hotel sin ningún permiso extra ni función `SECURITY DEFINER`: la política `tenant_isolation` hace que un `UPDATE` solo vea y cambie la fila del hotel de la sesión, y uno dirigido a otro hotel afecta 0 filas. Las pruebas (`test_policies_api.py`) lo comprueban con el rol real de la API. `GET /api/auth/me` lee la zona de esa fila en cada petición, por eso el cambio llega a la sesión sin volver a iniciar sesión.

**Funciones de la plataforma** (todas en `staysync_constraints.sql`):

| Función | Uso | Quién la ejecuta |
| --- | --- | --- |
| `app_current_hotel_id()` | Devuelve el hotel de la sesión; base de las políticas RLS | Las políticas y los valores por defecto |
| `auth_find_user_by_email(email)` | Login y "olvidé mi contraseña": encuentra al usuario y su hotel antes de que exista contexto | `staysync_app` |
| `auth_find_session(refresh_token_hash)` | Encuentra la sesión y su hotel por el hash de un token. La renovación ya no la usa (el hotel sale del `hid` firmado del refresh token); se conserva para quien la necesite | `staysync_app` |
| `auth_find_token(token_hash)` | Abrir el enlace de recuperación o de alta | `staysync_app` |
| `jobs_active_hotels()` | Las tareas programadas (el worker de correos, el recordatorio) obtienen los hoteles activos con su zona horaria y procesan uno por uno | `staysync_app` |
| `provision_hotel(nombre, slug, zona)` | Alta de un hotel: crea `hotels`, `hotel_settings` y los cuatro cargos extra iniciales. Después, el panel fija el contexto del hotel nuevo e invita al primer gerente | `staysync_platform` (la API del panel la permite solo a `super_admin`) |

Las funciones `auth_*`, `jobs_*` y `provision_hotel` son `SECURITY DEFINER`: se saltan el RLS para una tarea concreta. Las de autenticación y tareas solo devuelven lo mínimo para identificar el hotel; con ese dato, la API fija el contexto y sigue con consultas normales. El panel no las necesita para su propio login, porque las tablas `platform_*` no tienen RLS.

## Épicas 1 y 2 · Acceso y usuarios

Cinco tablas controlan quién entra al sistema, con qué permisos, desde qué dispositivos y qué hizo cada quien.

### users

**Función:** guarda a cada persona de un hotel que usa el sistema y su rol, del que dependen los menús y permisos. Cada usuario pertenece a un solo hotel. Al personal de limpieza le asigna una locación, que filtra sus pendientes y avisos. Desactivar un usuario le quita el acceso sin borrar su historial de reservaciones, pagos y cortes. **Satisface:** RF-01, RF-03, RF-04, RF-05; HU-01, HU-03 a HU-05.

| Columna | Tipo | Nulo | Llave / default | Descripción |
| --- | --- | --- | --- | --- |
| `id` | bigint | No | PK | Identificador |
| `full_name` | varchar(120) | No |  | Nombre completo |
| `email` | varchar(160) | No | UQ en toda la plataforma (sin distinguir mayúsculas) | Correo para iniciar sesión. Es único entre todos los hoteles para que el login no pida elegir hotel: el hotel sale del usuario |
| `password_hash` | varchar(255) | Sí |  | Hash de la contraseña; vacío hasta que el usuario la define con su enlace de alta |
| `role` | user_role | No |  | Gerente, Recepcionista o Personal de limpieza |
| `location_id` | bigint | Sí | FK → locations | Locación asignada (del mismo hotel); obligatoria si el rol es limpieza |
| `is_active` | boolean | No | true | `false` = desactivado: no inicia sesión ni recupera contraseña |
| `last_login_at` | timestamptz | Sí |  | Último inicio de sesión |
| `created_at` / `updated_at` | timestamptz | No | now() | Alta y última modificación |

### user_sessions

**Función:** registra cada sesión abierta por dispositivo. Permite expirar sesiones por inactividad (8 horas; 12 horas como máximo en total) y cerrarlas todas de inmediato cuando cambia el rol, la contraseña o el usuario se desactiva. `refresh_token_hash` guarda el SHA-256 del refresh token **vigente**, que es un JWT con el `sid` (esta sesión) y el `hid` (el hotel) firmados: al renovar, la API fija el hotel con ese `hid`, carga la sesión por `id` y compara el hash; cada renovación guarda el hash del token nuevo (rotación) y presentar uno anterior revoca la sesión completa (detección de reutilización). **Satisface:** RF-01; HU-01, HU-02, HU-04, HU-05.

| Columna | Tipo | Nulo | Llave / default | Descripción |
| --- | --- | --- | --- | --- |
| `id` | bigint | No | PK | Identificador |
| `user_id` | bigint | No | FK → users (cascada) | Dueño de la sesión |
| `refresh_token_hash` | varchar(255) | No | UQ | Hash del token de renovación |
| `user_agent` | varchar(255) | Sí |  | Navegador o dispositivo |
| `ip_address` | inet | Sí |  | IP de origen |
| `created_at` | timestamptz | No | now() | Inicio de la sesión |
| `last_activity_at` | timestamptz | No | now() | Última actividad; base para expirar por inactividad |
| `expires_at` | timestamptz | No |  | Vencimiento absoluto |
| `revoked_at` | timestamptz | Sí |  | Momento en que se cerró a la fuerza |

### auth_tokens

**Función:** guarda los enlaces de un solo uso que se envían por correo: recuperar contraseña y definir contraseña al dar de alta un usuario. Solo se guarda el hash del token. Al abrir el enlace, se busca con `auth_find_token()`. **Satisface:** RF-02; HU-02, HU-03.

| Columna | Tipo | Nulo | Llave / default | Descripción |
| --- | --- | --- | --- | --- |
| `id` | bigint | No | PK | Identificador |
| `user_id` | bigint | No | FK → users (cascada) | Usuario al que pertenece el enlace |
| `purpose` | auth_token_purpose | No |  | Recuperación o alta |
| `token_hash` | varchar(255) | No | UQ | Hash del token del enlace |
| `expires_at` | timestamptz | No |  | Vencimiento del enlace |
| `used_at` | timestamptz | Sí |  | Momento de uso; si tiene valor ya no sirve |
| `created_at` | timestamptz | No | now() | Emisión |

### push_subscriptions

**Función:** guarda la suscripción Web Push (VAPID) de cada celular o navegador del personal, necesaria para enviarle avisos de habitación sucia o tarea asignada. Un usuario puede tener varios dispositivos. **Satisface:** RF-47; HU-25, HU-26.

| Columna | Tipo | Nulo | Llave / default | Descripción |
| --- | --- | --- | --- | --- |
| `id` | bigint | No | PK | Identificador |
| `user_id` | bigint | No | FK → users (cascada) | Usuario del dispositivo |
| `endpoint` | text | No | UQ | URL del servicio push del navegador |
| `p256dh_key` | varchar(255) | No |  | Llave pública de cifrado del navegador |
| `auth_key` | varchar(255) | No |  | Secreto de autenticación del navegador |
| `user_agent` | varchar(255) | Sí |  | Dispositivo |
| `created_at` | timestamptz | No | now() | Alta de la suscripción |

### audit_logs

**Función:** bitácora que registra quién hizo cada operación sobre reservaciones, pagos, usuarios y configuración, con el antes y el después del cambio. El autor puede ser un usuario del hotel, un miembro de StaySync (soporte) o el sistema, nunca dos a la vez. También registra los regresos de estado confirmados por el usuario. Las acciones automáticas también pertenecen a un hotel, porque las tareas programadas corren dentro del contexto de cada hotel. **Satisface:** RF-06; HU-03 a HU-05, HU-14, HU-15.

| Columna | Tipo | Nulo | Llave / default | Descripción |
| --- | --- | --- | --- | --- |
| `id` | bigint | No | PK | Identificador |
| `user_id` | bigint | Sí | FK → users | Usuario del hotel que hizo la acción |
| `platform_user_id` | bigint | Sí | FK → platform_users | Miembro de StaySync que hizo la acción (soporte); no puede ir junto con `user_id`. Ambos vacíos = acción automática del sistema |
| `action` | varchar(60) | No |  | `create`, `update`, `deactivate`, `status_change`, `status_rollback`, `support_access`, etc. |
| `entity_type` | varchar(60) | No |  | Tipo de registro afectado (`reservation`, `payment`, `user`...) |
| `entity_id` | bigint | No |  | Id del registro afectado |
| `old_values` / `new_values` | jsonb | Sí |  | Valores antes y después del cambio |
| `ip_address` | inet | Sí |  | IP de origen |
| `created_at` | timestamptz | No | now() | Momento de la operación |

## Épica 3 · Configuración del hotel

Siete tablas describen el inventario de cada hotel y sus reglas: locaciones, tipos, habitaciones, tarifas, políticas y catálogo de cargos. Solo el gerente del hotel las modifica.

### locations

**Función:** registra las locaciones de cada hotel (el Gorrión tiene 2). Separa habitaciones, personal de limpieza, turnos de caja y reportes por locación. Una locación con habitaciones o reservaciones no se borra, solo se desactiva. **Satisface:** RF-07; HU-06.

| Columna | Tipo | Nulo | Llave / default | Descripción |
| --- | --- | --- | --- | --- |
| `id` | bigint | No | PK | Identificador |
| `name` | varchar(80) | No | Índice único `(hotel_id, lower(name))` | Nombre de la locación; no se repite dentro del hotel, sin distinguir mayúsculas de minúsculas |
| `address` | varchar(255) | No |  | Dirección |
| `is_active` | boolean | No | true | `false` = desactivada |
| `created_at` / `updated_at` | timestamptz | No | now() | Alta y última modificación |

### room_types

**Función:** define cada tipo de habitación con su capacidad, precio base por noche y costo por persona extra. El departamento es un tipo con `category = apartment`, por eso comparte todas las reglas de una habitación. **Satisface:** RF-08, RF-09; HU-07, HU-09, HU-10.

| Columna | Tipo | Nulo | Llave / default | Descripción |
| --- | --- | --- | --- | --- |
| `id` | bigint | No | PK | Identificador |
| `name` | varchar(80) | No | Índice único `(hotel_id, lower(name))` | Nombre del tipo; no se repite dentro del hotel, sin distinguir mayúsculas de minúsculas |
| `category` | room_category | No | room | Habitación o departamento |
| `description` | text | Sí |  | Características comunes |
| `included_capacity` | smallint | No |  | Personas incluidas en la tarifa (mínimo 1) |
| `max_capacity` | smallint | No |  | Capacidad máxima; no menor que la incluida |
| `base_price` | numeric(10,2) | No |  | Precio base por noche |
| `extra_person_price` | numeric(10,2) | No | 0 | Costo por persona extra por noche |
| `is_active` | boolean | No | true | `false` = desactivado |
| `created_at` / `updated_at` | timestamptz | No | now() | Alta y última modificación |

### rooms

**Función:** es el inventario físico: cada habitación y el departamento, con su locación, su tipo y su estado operativo actual. Es la tabla que reservaciones, limpieza y mantenimiento consultan y actualizan. **Satisface:** RF-08, RF-37, RF-42; HU-08, HU-09, HU-24.

| Columna | Tipo | Nulo | Llave / default | Descripción |
| --- | --- | --- | --- | --- |
| `id` | bigint | No | PK | Identificador, único en toda la base |
| `location_id` | bigint | No | FK → locations | Locación donde está (del mismo hotel) |
| `room_type_id` | bigint | No | FK → room_types | Tipo de habitación (del mismo hotel) |
| `code` | varchar(30) | No | Índice único `(location_id, lower(code))` | Número o nombre; no se repite en la misma locación, sin distinguir mayúsculas de minúsculas |
| `status` | room_status | No | available | Disponible, Ocupada, Sucia, En limpieza o Fuera de servicio |
| `is_active` | boolean | No | true | `false` = no aparece en disponibilidad |
| `notes` | text | Sí |  | Notas internas |
| `created_at` / `updated_at` | timestamptz | No | now() | Alta y última modificación |

### seasons

**Función:** define las temporadas de cada hotel por rango de fechas. Si dos temporadas se traslapan, el sistema avisa (el traslape se guarda igual) y se aplica la de mayor `priority`; si empatan, la que empezó más tarde y, si también empatan, la de menor `id`. Una temporada no se borra: se desactiva (`is_active = false`). **Satisface:** RF-09, RF-10; HU-10.

| Columna | Tipo | Nulo | Llave / default | Descripción |
| --- | --- | --- | --- | --- |
| `id` | bigint | No | PK | Identificador |
| `name` | varchar(80) | No | Índice único `(hotel_id, lower(name))` | Nombre (por ejemplo, Semana Santa); no se repite dentro del hotel, sin distinguir mayúsculas de minúsculas, ni siquiera con una temporada desactivada |
| `start_date` | date | No |  | Primer día |
| `end_date` | date | No |  | Último día, inclusivo; no anterior al inicio |
| `priority` | smallint | No | 0 | Desempate cuando se traslapan |
| `is_active` | boolean | No | true | `false` = no se aplica |
| `created_at` / `updated_at` | timestamptz | No | now() | Alta y última modificación |

### season_rates

**Función:** guarda el precio por noche de cada tipo de habitación dentro de cada temporada. Un tipo sin renglón aquí usa su `base_price` en esa temporada. El costo por persona extra no varía por temporada: siempre es el `extra_person_price` del tipo. Es una tabla intermedia (relación muchos a muchos entre temporadas y tipos); las llaves compuestas exigen que temporada y tipo sean del mismo hotel. **Satisface:** RF-09, RF-10; HU-10.

| Columna | Tipo | Nulo | Llave / default | Descripción |
| --- | --- | --- | --- | --- |
| `season_id` | bigint | No | PK, FK → seasons (cascada) | Temporada |
| `room_type_id` | bigint | No | PK, FK → room_types | Tipo de habitación |
| `price_per_night` | numeric(10,2) | No |  | Precio por noche en esa temporada |

### hotel_settings

**Función:** guarda las políticas de cada hotel en una fila propia: anticipo, apartado, vigencia para reprogramar, horarios y zona horaria. El sistema las aplica sin depender de la memoria del personal. Se crea junto con el hotel en `provision_hotel()`. **Satisface:** RF-11, RF-19, RF-22, RF-29; HU-11.

| Columna | Tipo | Nulo | Llave / default | Descripción |
| --- | --- | --- | --- | --- |
| `hotel_id` | bigint | No | PK, FK → hotels | Hotel al que pertenecen las políticas (relación 1 a 1) |
| `deposit_percentage` | numeric(5,2) | No | 50 | Porcentaje de anticipo (0 a 100) |
| `hold_hours` | smallint | No | 24 | Horas de apartado sin anticipo; mayor que 0 |
| `reschedule_validity_value` | smallint | No | 3 | Cantidad de la vigencia del anticipo para reprogramar |
| `reschedule_validity_unit` | validity_unit | No | month | Días o meses |
| `check_in_time` | time | No | 15:00 | Hora de check-in |
| `check_out_time` | time | No | 12:00 | Hora de check-out; base para sugerir salida tardía |
| `timezone` | varchar(50) | No | America/Mexico_City | Zona horaria del hotel (nombre IANA, validado por la API); las tareas programadas la usan para recordatorios y vencimientos. Vive aquí y no en `hotels`: ver «Cómo se aíslan los hoteles» |
| `updated_by` | bigint | Sí | FK → users | Último gerente que la modificó; vacío mientras nadie cambie los valores iniciales |
| `updated_at` | timestamptz | No | now() | Última modificación |

### extra_charge_types

**Función:** catálogo de cargos extra de cada hotel con su monto sugerido. `provision_hotel()` crea cuatro iniciales: persona adicional, salida tardía, mascota y daños. `system_code` marca los que el sistema sugiere solo, como la salida tardía en el check-out; esos no se desactivan. **Satisface:** RF-12, RF-29; HU-11, HU-19.

| Columna | Tipo | Nulo | Llave / default | Descripción |
| --- | --- | --- | --- | --- |
| `id` | bigint | No | PK | Identificador |
| `name` | varchar(80) | No | Índice único `(hotel_id, lower(name))` | Nombre del cargo; no se repite dentro del hotel, sin distinguir mayúsculas de minúsculas. Los cargos del sistema también se pueden renombrar: el sistema los busca por `system_code` |
| `suggested_amount` | numeric(10,2) | No |  | Monto sugerido; se puede ajustar al aplicarlo |
| `system_code` | varchar(30) | Sí | UQ junto con `hotel_id` | Código interno, por ejemplo `late_checkout`; uno por hotel. La API no lo muestra ni lo cambia, y un cargo con código no se puede desactivar |
| `is_active` | boolean | No | true | `false` = no aparece en el catálogo |
| `created_at` / `updated_at` | timestamptz | No | now() | Alta y última modificación |

## Épicas 4 y 5 · Reservaciones y estancia

Seis tablas cubren todo el ciclo del huésped: la reservación, las habitaciones y noches que aparta, sus cambios de estado, el check-in, los cargos extra y el check-out.

### guests

**Función:** catálogo de huéspedes de cada hotel. Permite buscar a uno ya registrado y reutilizar sus datos en una nueva reservación. Cada hotel tiene su propio catálogo: si la misma persona se hospeda en dos hoteles, son dos registros y ninguno ve los datos del otro. El correo es opcional: sin correo, el comprobante se entrega impreso. **Satisface:** RF-14, RF-15; HU-13.

| Columna | Tipo | Nulo | Llave / default | Descripción |
| --- | --- | --- | --- | --- |
| `id` | bigint | No | PK | Identificador |
| `full_name` | varchar(150) | No |  | Nombre completo (con índice para buscar) |
| `phone` | varchar(30) | No |  | Teléfono (con índice para buscar) |
| `email` | varchar(160) | Sí |  | Correo para confirmaciones y comprobantes |
| `origin` | varchar(120) | Sí |  | Procedencia |
| `notes` | text | Sí |  | Notas internas |
| `created_at` / `updated_at` | timestamptz | No | now() | Alta y última modificación |

### reservations

**Función:** encabezado de cada reservación: folio, huésped, estado, vencimiento del apartado y datos del check-in y check-out. No guarda fechas ni totales: las fechas viven en `reservation_rooms` y los totales se calculan en `v_reservation_account`. El check-in (HU-18) guarda aquí la identificación y la hora real de llegada, pasa la reservación a «En estancia» y su historial queda en `reservation_status_history`; al regresar de «En estancia» a «Confirmada» se limpia `actual_check_in_at` y las habitaciones «Ocupada» vuelven a «Disponible». **Satisface:** RF-14, RF-18 a RF-26, RF-28, RF-29; HU-13 a HU-18, HU-20.

| Columna | Tipo | Nulo | Llave / default | Descripción |
| --- | --- | --- | --- | --- |
| `id` | bigint | No | PK | Identificador |
| `folio` | varchar(20) | No | UQ junto con `hotel_id` | Folio visible para el huésped; cada hotel lleva su propia numeración |
| `guest_id` | bigint | No | FK → guests | Huésped titular (del mismo hotel) |
| `status` | reservation_status | No | pending_deposit | Estado actual de la reservación |
| `source` | reservation_source | Sí |  | Canal: teléfono, mensaje o en persona |
| `deposit_percentage` | numeric(5,2) | No |  | Copia del porcentaje de anticipo vigente al crearla |
| `hold_expires_at` | timestamptz | Sí |  | Vencimiento del apartado sin anticipo |
| `confirmed_at` | timestamptz | Sí |  | Momento en que se cubrió el anticipo; inicia la vigencia para reprogramar |
| `actual_check_in_at` | timestamptz | Sí |  | Hora real de llegada |
| `id_document_type` | id_document_type | Sí |  | Identificación presentada en el check-in |
| `id_document_number` | varchar(40) | Sí |  | Número de la identificación; va junto con el tipo |
| `actual_check_out_at` | timestamptz | Sí |  | Hora real de salida; no anterior a la llegada |
| `cancellation_type` | cancellation_type | Sí |  | Obligatorio si el estado es Cancelada |
| `cancelled_at` | timestamptz | Sí |  | Momento de la cancelación |
| `notes` | text | Sí |  | Notas internas |
| `created_by` | bigint | No | FK → users | Usuario que la creó |
| `created_at` / `updated_at` | timestamptz | No | now() | Alta y última modificación |

### reservation_rooms

**Función:** cada habitación que aparta una reservación, con sus fechas y número de personas. Aquí vive la barrera contra la sobreventa: una restricción de exclusión impide que la misma habitación tenga dos rangos de fechas activos que se traslapen. La restricción no necesita incluir `hotel_id` porque `room_id` ya es único en toda la base. Al modificar una reservación (HU-15) las filas actuales y sus noches se borran y se insertan las nuevas en la misma transacción (el rol de la aplicación tiene `DELETE` en esta tabla desde la migración `0010`): `released_at` queda solo para cancelación, no-show y vencimiento, y el estado anterior de la estancia se conserva en `audit_logs` (`reservation_modified`, con el antes y el después). HU-17 reprograma con la misma lógica (`reservation_rescheduled`): solo «Confirmada», la vigencia se cuenta desde `confirmed_at` en la zona del hotel y limita todas las noches de la nueva estancia (la última noche ≤ fecha límite); si hubiera cargos extra o tareas de limpieza ligados a estas filas (sin cascada), el cambio se rechaza con 409 `stay_has_linked_records`. **Satisface:** RF-13, RF-14, RF-16, RF-19 a RF-23; HU-12, HU-13, HU-15 a HU-17.

| Columna | Tipo | Nulo | Llave / default | Descripción |
| --- | --- | --- | --- | --- |
| `id` | bigint | No | PK | Identificador |
| `reservation_id` | bigint | No | FK → reservations (cascada) | Reservación a la que pertenece |
| `room_id` | bigint | No | FK → rooms | Habitación apartada (del mismo hotel) |
| `check_in_date` | date | No |  | Fecha de entrada |
| `check_out_date` | date | No |  | Fecha de salida; posterior a la entrada |
| `guests_count` | smallint | No |  | Personas en esta habitación (mínimo 1); se ajusta en el check-in (HU-18), sin tocar las noches congeladas |
| `released_at` | timestamptz | Sí |  | Vacío = bloquea la habitación; con valor = liberada por cancelación, no-show o vencimiento |
| `created_at` / `updated_at` | timestamptz | No | now() | Alta y última modificación |

### reservation_room_nights

**Función:** desglose por noche de cada habitación reservada, con el precio congelado al momento de reservar (tarifa base o de temporada) y las personas extra. Garantiza que un cambio de tarifa no altere reservaciones existentes y da las noches vendidas para el reporte de ocupación. **Satisface:** RF-10, RF-17, RF-20, RF-48; HU-10, HU-13, HU-31.

| Columna | Tipo | Nulo | Llave / default | Descripción |
| --- | --- | --- | --- | --- |
| `id` | bigint | No | PK | Identificador |
| `reservation_room_id` | bigint | No | FK → reservation_rooms (cascada); UQ junto con `night_date` | Habitación reservada |
| `night_date` | date | No |  | Noche cobrada |
| `season_id` | bigint | Sí | FK → seasons | Temporada aplicada; vacío = tarifa base |
| `room_rate` | numeric(10,2) | No |  | Precio de la noche |
| `extra_persons` | smallint | No | 0 | Personas por encima de la capacidad incluida |
| `extra_person_rate` | numeric(10,2) | No | 0 | Costo por persona extra en esa noche |

### reservation_status_history

**Función:** historial de cada cambio de estado de una reservación, automático o manual. Marca los regresos a un estado anterior que el usuario confirmó y alimenta el reporte de cancelaciones y no-shows. Al cancelar a petición del huésped (HU-16) el motivo opcional se guarda en `reason` y `reservations.cancellation_type = guest_request`; el No-show guarda el motivo fijo «El huésped no llegó el día de entrada». Ambos llenan `reservation_rooms.released_at` y conservan los pagos. **Satisface:** RF-18, RF-50; HU-14, HU-16.

| Columna | Tipo | Nulo | Llave / default | Descripción |
| --- | --- | --- | --- | --- |
| `id` | bigint | No | PK | Identificador |
| `reservation_id` | bigint | No | FK → reservations (cascada) | Reservación |
| `from_status` | reservation_status | Sí |  | Estado anterior; vacío al crearla |
| `to_status` | reservation_status | No |  | Estado nuevo |
| `is_rollback` | boolean | No | false | `true` = regreso a un estado anterior confirmado |
| `reason` | varchar(255) | Sí |  | Motivo del cambio |
| `changed_by` | bigint | Sí | FK → users | Autor; vacío = cambio automático del sistema |
| `changed_at` | timestamptz | No | now() | Momento del cambio |

### reservation_charges

**Función:** cargos extra agregados a la cuenta de la estancia, tomados del catálogo o capturados libremente con descripción y monto. Aparecen en el estado de cuenta del check-out. El check-in (HU-18) agrega aquí, por habitación, el cargo de sistema `additional_person` de las personas que llegan por encima de lo ya cobrado (`quantity` = personas, `unit_amount` = noches × `extra_person_price` del tipo); bajar el número de personas no reembolsa nada. **Satisface:** RF-27, RF-28, RF-29; HU-19, HU-20.

| Columna | Tipo | Nulo | Llave / default | Descripción |
| --- | --- | --- | --- | --- |
| `id` | bigint | No | PK | Identificador |
| `reservation_id` | bigint | No | FK → reservations (cascada) | Reservación a la que se carga |
| `reservation_room_id` | bigint | Sí | FK → reservation_rooms | Habitación a la que aplica, si se quiere precisar |
| `extra_charge_type_id` | bigint | Sí | FK → extra_charge_types | Cargo del catálogo del hotel; vacío = cargo libre |
| `description` | varchar(255) | Sí |  | Obligatoria si el cargo es libre |
| `quantity` | smallint | No | 1 | Cantidad (mayor que 0) |
| `unit_amount` | numeric(10,2) | No |  | Monto final por unidad, ya ajustado |
| `created_by` | bigint | No | FK → users | Usuario que lo registró |
| `created_at` | timestamptz | No | now() | Momento del registro |

## Épica 6 · Pagos y caja

Tres tablas registran cada peso cobrado y lo ligan al turno de caja de quien lo recibió, para cuadrar el corte por recepcionista y por locación.

### cash_shifts

**Función:** turno de caja de una recepcionista en una locación, desde que abre con su fondo inicial hasta el corte con el efectivo contado. Un índice parcial permite como máximo un turno abierto por usuario. El efectivo esperado y la diferencia se calculan en `v_cash_shift_summary`. **Satisface:** RF-34, RF-35, RF-36; HU-22, HU-23.

| Columna | Tipo | Nulo | Llave / default | Descripción |
| --- | --- | --- | --- | --- |
| `id` | bigint | No | PK | Identificador |
| `user_id` | bigint | No | FK → users | Recepcionista o gerente dueño del turno |
| `location_id` | bigint | No | FK → locations | Locación donde cobra |
| `opening_float` | numeric(10,2) | No |  | Fondo inicial |
| `opened_at` | timestamptz | No | now() | Apertura del turno |
| `counted_cash` | numeric(10,2) | Sí |  | Efectivo contado en el corte |
| `closed_at` | timestamptz | Sí |  | Cierre del turno; va junto con `counted_cash` |
| `notes` | text | Sí |  | Observaciones del corte |

### payments

**Función:** encabezado de cada cobro: a qué reservación se aplica, en qué turno se recibió, su concepto y su número de comprobante. Como todo pago exige un turno, no se puede cobrar sin caja abierta. Quién cobró y en qué locación se obtienen del turno. **Satisface:** RF-31, RF-33, RF-36; HU-21.

| Columna | Tipo | Nulo | Llave / default | Descripción |
| --- | --- | --- | --- | --- |
| `id` | bigint | No | PK | Identificador |
| `reservation_id` | bigint | No | FK → reservations | Reservación que se paga |
| `cash_shift_id` | bigint | No | FK → cash_shifts | Turno en que se recibió |
| `concept` | payment_concept | No |  | Anticipo, saldo o liquidación |
| `receipt_number` | varchar(20) | No | UQ junto con `hotel_id` | Número de comprobante; cada hotel lleva su propia numeración |
| `printed_at` | timestamptz | Sí |  | Momento en que se imprimió el comprobante |
| `notes` | text | Sí |  | Observaciones |
| `created_at` | timestamptz | No | now() | Momento del cobro |

### payment_lines

**Función:** el detalle por método de cada pago, para que un mismo cobro combine efectivo, transferencia y terminal. En efectivo guarda lo recibido para calcular el cambio; en transferencia y terminal exige la referencia. **Satisface:** RF-31, RF-32, RF-35, RF-49; HU-21, HU-23, HU-32.

| Columna | Tipo | Nulo | Llave / default | Descripción |
| --- | --- | --- | --- | --- |
| `id` | bigint | No | PK | Identificador |
| `payment_id` | bigint | No | FK → payments (cascada) | Pago al que pertenece |
| `method` | payment_method | No |  | Efectivo, transferencia o terminal |
| `amount` | numeric(10,2) | No |  | Monto aplicado a la cuenta (mayor que 0) |
| `amount_received` | numeric(10,2) | Sí |  | Solo efectivo: lo que entregó el huésped. Cambio = `amount_received` − `amount` |
| `reference` | varchar(60) | Sí |  | Referencia bancaria o de terminal; obligatoria fuera de efectivo |

## Épica 7 · Limpieza y mantenimiento

Dos tablas coordinan al personal de limpieza desde el celular y dan seguimiento a las fallas hasta que la habitación vuelve a rentarse.

### cleaning_tasks

**Función:** cada tarea de limpieza de una habitación, normalmente creada por un check-out. Registra si la asignó recepción o la tomó el propio empleado, y las horas de inicio y fin. Un índice parcial permite una sola tarea abierta por habitación, así una tarea tomada deja de estar disponible para los demás. **Satisface:** RF-30, RF-38, RF-39, RF-40; HU-25, HU-26, HU-27.

| Columna | Tipo | Nulo | Llave / default | Descripción |
| --- | --- | --- | --- | --- |
| `id` | bigint | No | PK | Identificador |
| `room_id` | bigint | No | FK → rooms | Habitación por limpiar |
| `reservation_room_id` | bigint | Sí | FK → reservation_rooms | Check-out que la originó, si aplica |
| `status` | cleaning_task_status | No | pending | Pendiente, asignada, en limpieza, terminada o cancelada |
| `assigned_to` | bigint | Sí | FK → users | Empleado responsable; obligatorio salvo en pendiente o cancelada |
| `assigned_by` | bigint | Sí | FK → users | Quien la asignó; vacío con responsable = la tomó el propio empleado |
| `assigned_at` | timestamptz | Sí |  | Momento de la asignación |
| `started_at` | timestamptz | Sí |  | Botón «Iniciar limpieza» |
| `finished_at` | timestamptz | Sí |  | Botón «Terminar»; no anterior al inicio |
| `created_at` | timestamptz | No | now() | Alta de la tarea |

### maintenance_reports

**Función:** reportes de fallas con descripción y foto opcional. Si la falla impide usar la habitación (`blocks_room`), esta pasa a Fuera de servicio y sale de la disponibilidad. El gerente da seguimiento y, al cerrar el reporte, la habitación recupera su estado real (Ocupada, Sucia, En limpieza o Disponible) si ningún otro reporte abierto la bloquea. **Satisface:** RF-41, RF-42, RF-43; HU-28.

| Columna | Tipo | Nulo | Llave / default | Descripción |
| --- | --- | --- | --- | --- |
| `id` | bigint | No | PK | Identificador |
| `room_id` | bigint | No | FK → rooms | Habitación con la falla |
| `reported_by` | bigint | No | FK → users | Quien reportó |
| `description` | text | No |  | Descripción de la falla |
| `photo_path` | varchar(255) | Sí |  | Ruta de la foto tomada con el celular, dentro de una carpeta por hotel (`hotels/{hotel_id}/...`) |
| `blocks_room` | boolean | No | false | `true` = la habitación no se puede usar |
| `status` | maintenance_status | No | open | Abierto, en proceso o cerrado |
| `resolution_notes` | text | Sí |  | Cómo se resolvió |
| `closed_by` | bigint | Sí | FK → users | Gerente que lo cerró |
| `closed_at` | timestamptz | Sí |  | Momento del cierre; obligatorio si el estado es cerrado |
| `created_at` | timestamptz | No | now() | Momento del reporte |

## Épica 8 · Notificaciones

Dos tablas registran los avisos que salen del sistema: los correos vía Resend a huéspedes y usuarios, y las notificaciones internas y push al personal.

### email_notifications

**Función:** bitácora y cola de correos. Guarda cada confirmación, recordatorio, aviso de cambio o cancelación, comprobante de pago y correo de cuenta, con su estado de envío. La tarea programada del recordatorio la usa para no enviar dos veces y para reenviar según la nueva fecha si la reservación se reprogramó. El remitente muestra el nombre del hotel (`hotels.name`). **Satisface:** RF-02, RF-33, RF-44, RF-45, RF-46; HU-02, HU-03, HU-21, HU-29, HU-30, TEC-08.

**Correos al huésped (HU-29).** `GuestNotifier` encola `reservation_confirmed`, `reservation_changed`, `reservation_rescheduled` y `reservation_cancelled` en la misma transacción que cambia la reservación, solo si el huésped tiene correo, con `reservation_id`; `payment_receipt` se liga además a `payment_id`. `template_data` guarda una copia de lo que dice el correo (folio, fechas, locación, habitaciones, total, anticipo pagado, saldo y horarios de entrada y salida) tal como estaba al encolarlo, así que si la reservación cambia después, el correo ya enviado sigue mostrando lo confirmado. El nombre del hotel (`hotels.name`) lo agrega el worker al enviar: es el remitente y el encabezado de todas las plantillas. La pestaña «Correos enviados» lee esta tabla con `GET /api/reservaciones/{id}/correos`.

**Cola y reintentos.** Los procesos solo insertan la fila con estado `queued`, dentro de su propia transacción (si esta se revierte, el correo desaparece). Un proceso en segundo plano (`staysync-email-worker`) recorre los hoteles activos (`jobs_active_hotels()`) y, por hotel, toma en una transacción los correos `queued` cuya hora ya llegó (`coalesce(next_attempt_at, scheduled_for, created_at) <= now()`) con `FOR UPDATE SKIP LOCKED`, de modo que dos procesos nunca envían el mismo. Si Resend lo acepta, la fila pasa a `sent` con `provider_message_id` y `sent_at`. Si falla por algo pasajero (red, tiempo agotado, límite de peticiones, error del proveedor), `attempt_count` sube en 1 y `next_attempt_at` se fija 1, 5 y 25 minutos después; si falla de nuevo tras el tercer reintento, pasa a `failed` con `error_message`. Un rechazo definitivo (datos inválidos) pasa a `failed` sin reintentos. Cada petición a Resend lleva una llave de idempotencia por fila e intento, para no duplicar el correo si el proceso se detiene antes de confirmar. Las variables secretas de `template_data` (enlaces de activación y de restablecimiento) se eliminan de la fila cuando queda `sent` o `failed`.

| Columna | Tipo | Nulo | Llave / default | Descripción |
| --- | --- | --- | --- | --- |
| `id` | bigint | No | PK | Identificador |
| `type` | email_type | No |  | Tipo de correo |
| `recipient_email` | varchar(160) | No |  | Dirección a la que realmente se envió |
| `reservation_id` | bigint | Sí | FK → reservations | Reservación relacionada |
| `payment_id` | bigint | Sí | FK → payments | Pago, para comprobantes |
| `user_id` | bigint | Sí | FK → users | Usuario, para correos de cuenta |
| `status` | email_status | No | queued | En cola, enviado o fallido |
| `scheduled_for` | timestamptz | Sí |  | Momento programado (recordatorio un día antes) |
| `attempt_count` | smallint | No | 0 | Reintentos ya usados (0 a 3: `CHECK attempt_count BETWEEN 0 AND 3`) |
| `next_attempt_at` | timestamptz | Sí |  | Cuándo puede correr el siguiente intento; nulo = de inmediato (o en `scheduled_for`) |
| `template_data` | jsonb | No | `'{}'` | Variables de la plantilla (nombre, fechas, enlace). Las secretas se borran al terminar |
| `provider_message_id` | varchar(100) | Sí |  | Id que devuelve Resend |
| `error_message` | text | Sí |  | Último error (máximo 500 caracteres); queda también si el correo terminó enviándose tras un reintento |
| `sent_at` | timestamptz | Sí |  | Momento del envío; obligatorio si el estado es enviado |
| `created_at` | timestamptz | No | now() | Alta del registro |

Índice de la cola: `ix_email_notifications_due` sobre `(hotel_id, coalesce(next_attempt_at, scheduled_for, created_at)) WHERE status = 'queued'`; solo contiene los correos pendientes. Los correos del equipo de StaySync (invitaciones del panel) no pasan por esta tabla: se envían directo y quedan en `platform_audit_logs` (`email_sent`).

### staff_notifications

**Función:** bandeja de notificaciones del personal dentro del sistema y registro del envío push. Avisa a limpieza cuando una habitación de su locación queda sucia o se le asigna una tarea, y al gerente cuando se reporta una falla. **Satisface:** RF-30, RF-47; HU-25, HU-26, HU-28, HU-46.

| Columna | Tipo | Nulo | Llave / default | Descripción |
| --- | --- | --- | --- | --- |
| `id` | bigint | No | PK | Identificador |
| `user_id` | bigint | No | FK → users | Destinatario |
| `type` | staff_notification_type | No |  | Habitación sucia, tarea asignada o falla reportada |
| `title` | varchar(120) | No |  | Título del aviso |
| `body` | varchar(255) | Sí |  | Texto del aviso |
| `room_id` | bigint | Sí | FK → rooms | Habitación relacionada |
| `cleaning_task_id` | bigint | Sí | FK → cleaning_tasks | Tarea relacionada |
| `maintenance_report_id` | bigint | Sí | FK → maintenance_reports | Reporte relacionado; vacío en los avisos anteriores a HU-46 |
| `push_sent_at` | timestamptz | Sí |  | Momento en que salió el push |
| `read_at` | timestamptz | Sí |  | Momento en que el usuario la leyó |
| `created_at` | timestamptz | No | now() | Alta del aviso |

## Vistas y restricciones especiales

Dos vistas calculan los montos que no se guardan. Varias restricciones protegen reglas de negocio que la aplicación sola no garantiza con usuarios simultáneos o con varios hoteles. Todo está en `staysync_constraints.sql`.

Las dos vistas se crean con `security_invoker = true`, así respetan el RLS de quien las consulta. Sin esa opción, una vista corre con los permisos de su dueño y mostraría los datos de todos los hoteles.

### v_reservation_account

**Función:** estado de cuenta de cada reservación. Calcula hospedaje, anticipo requerido, cargos extra, pagos y saldo a partir de las noches, cargos y pagos registrados. **Satisface:** RF-17, RF-25, RF-28, RF-51; HU-13, HU-18, HU-20, HU-32.

| Columna | Cálculo |
| --- | --- |
| `reservation_id`, `hotel_id`, `folio`, `status` | Tomados de `reservations` |
| `check_in_date` / `check_out_date` | Primera entrada y última salida de sus habitaciones |
| `lodging_total` | Suma por noche de `room_rate` + `extra_persons` × `extra_person_rate`, solo habitaciones no liberadas |
| `deposit_required` | `lodging_total` × `deposit_percentage` / 100, redondeado a 2 decimales |
| `charges_total` | Suma de `quantity` × `unit_amount` de sus cargos extra |
| `deposit_paid` | Pagos con concepto anticipo |
| `paid_total` | Suma de todas sus líneas de pago |
| `balance_due` | `lodging_total` + `charges_total` − `paid_total` |

### v_cash_shift_summary

**Función:** corte de caja de cada turno, desglosado por método de pago, con el efectivo esperado contra el contado. **Satisface:** RF-35; HU-23.

| Columna | Cálculo |
| --- | --- |
| `cash_shift_id`, `hotel_id`, `user_id`, `location_id`, `opened_at`, `closed_at`, `opening_float`, `counted_cash` | Tomados de `cash_shifts` |
| `cash_total` / `transfer_total` / `terminal_total` | Suma de líneas de pago del turno por método |
| `expected_cash` | `opening_float` + `cash_total` |
| `cash_difference` | `counted_cash` − `expected_cash` (negativo = falta dinero) |

### Restricciones clave

| Restricción | Tabla | Regla que protege | RF |
| --- | --- | --- | --- |
| `tenant_isolation` (política RLS) | Todas salvo `hotels` y `platform_*` | Cada hotel solo ve y escribe sus propias filas | Todos |
| FKs compuestas `(hotel_id, x_id)` | Todas las tablas hijas | Ningún registro apunta a un registro de otro hotel | Todos |
| `users_email_lower_uq` (índice único) | users | Un correo identifica a un solo usuario en toda la plataforma | RF-01 |
| `locations_name_lower_uq` (índice único) | locations | El nombre de una locación no se repite dentro del hotel, sin distinguir mayúsculas | RF-07 |
| `room_types_name_lower_uq` (índice único) | room_types | El nombre de un tipo de habitación no se repite dentro del hotel, sin distinguir mayúsculas | RF-08 |
| `rooms_code_lower_uq` (índice único) | rooms | El número o nombre de una habitación no se repite dentro de su locación, sin distinguir mayúsculas | RF-08 |
| `platform_users_email_lower_uq` (índice único) | platform_users | Un correo identifica a un solo miembro del equipo de StaySync | — |
| `audit_logs_single_actor` (CHECK) | audit_logs | Cada acción tiene un solo autor: usuario del hotel, miembro de StaySync o sistema | RF-06 |
| `reservation_rooms_no_overlap` (EXCLUDE con `btree_gist`) | reservation_rooms | Una habitación no puede tener dos rangos de fechas activos que se traslapen, aunque dos usuarios reserven al mismo tiempo | RF-16 |
| `cash_shifts_one_open_per_user` (índice único parcial) | cash_shifts | Máximo un turno abierto por usuario | RF-34 |
| `cleaning_tasks_one_open_per_room` (índice único parcial) | cleaning_tasks | Una sola tarea abierta por habitación | RF-39 |
| `payment_lines_reference` (CHECK) | payment_lines | Transferencia y terminal requieren referencia | RF-32 |

Los demás CHECK validan montos no negativos, capacidades, rangos de fechas, el formato del `slug` del hotel y la coherencia entre estados y fechas de cierre; cada uno se menciona en la columna correspondiente de los diccionarios.

## Matriz de trazabilidad

51 de los 52 requerimientos se apoyan en al menos una tabla o vista; RF-52 (exportar a PDF) lo resuelve la API a partir de las consultas de reportes y no requiere tabla. La tabla `hotels`, las tablas `platform_*` del equipo de StaySync y el aislamiento por hotel no corresponden a un RF del Blueprint v2.0: soportan el modelo SaaS y aplican a todos los requerimientos.

| RF | Requerimiento | Tablas y vistas |
| --- | --- | --- |
| RF-01 | Iniciar y cerrar sesión | users, user_sessions, hotels (`status`) |
| RF-01 | Límite de intentos fallidos de inicio de sesión (TEC-04) | login_attempts |
| RF-02 | Recuperar contraseña por correo | auth_tokens, user_sessions, email_notifications |
| RF-03 | Crear, editar y desactivar usuarios | users, auth_tokens |
| RF-04 | Restringir funciones por rol | users (`role`) |
| RF-05 | Asignar locación al personal de limpieza | users (`location_id`) |
| RF-06 | Bitácora de operaciones | audit_logs, reservation_status_history |
| RF-07 | Gestionar locaciones | locations |
| RF-08 | Tipos, habitaciones y departamento | room_types, rooms |
| RF-09 | Tarifa base, temporadas y persona extra | room_types, seasons, season_rates |
| RF-10 | Aplicar la tarifa vigente a cada noche | reservation_room_nights, season_rates |
| RF-11 | Políticas del hotel | hotel_settings |
| RF-12 | Catálogo de cargos extra | extra_charge_types |
| RF-13 | Disponibilidad en tiempo real | rooms, reservation_rooms |
| RF-14 | Crear reservación con una o varias habitaciones | reservations, reservation_rooms, guests |
| RF-15 | Buscar huéspedes registrados | guests |
| RF-16 | Impedir reservas traslapadas | reservation_rooms (EXCLUDE) |
| RF-17 | Calcular total y anticipo | reservation_room_nights, reservations (`deposit_percentage`), v_reservation_account |
| RF-18 | Estados de la reservación | reservations (`status`), reservation_status_history |
| RF-19 | Liberar apartados vencidos | reservations (`hold_expires_at`), reservation_rooms (`released_at`) |
| RF-20 | Modificar reservación y recalcular | reservation_rooms, reservation_room_nights |
| RF-21 | Cancelar sin reembolso | reservations (`cancellation_type`), reservation_rooms (`released_at`) |
| RF-22 | Reprogramar dentro de la vigencia | hotel_settings, reservations (`confirmed_at`), reservation_rooms |
| RF-23 | Marcar no-show | reservations (`status`), reservation_rooms (`released_at`) |
| RF-24 | Check-in con identificación y hora real | reservations, reservation_rooms (`guests_count`) |
| RF-25 | Exigir el saldo para el check-in | payments, v_reservation_account |
| RF-26 | Habitación Ocupada y reservación En estancia | rooms (`status`), reservations (`status`) |
| RF-27 | Agregar cargos extra | reservation_charges, extra_charge_types |
| RF-28 | Check-out con estado de cuenta | v_reservation_account, payments |
| RF-29 | Hora de salida y cargo por salida tardía | reservations (`actual_check_out_at`), hotel_settings, extra_charge_types (`system_code`) |
| RF-30 | Habitación Sucia y aviso a limpieza | rooms, cleaning_tasks, staff_notifications |
| RF-31 | Pagos con métodos combinados | payments, payment_lines |
| RF-32 | Cambio en efectivo y referencias | payment_lines |
| RF-33 | Comprobante impreso o por correo | payments, email_notifications |
| RF-34 | Abrir turno con fondo inicial | cash_shifts |
| RF-35 | Corte por recepcionista y locación | cash_shifts, v_cash_shift_summary |
| RF-36 | No cobrar sin turno abierto | payments (`cash_shift_id` obligatorio) |
| RF-37 | Estado de cada habitación | rooms (`status`) |
| RF-38 | Asignar tareas de limpieza | cleaning_tasks |
| RF-39 | Tomar tareas de su locación | cleaning_tasks, users (`location_id`) |
| RF-40 | Actualizar estado desde el celular | cleaning_tasks, rooms |
| RF-41 | Reportar fallas con foto | maintenance_reports |
| RF-42 | Fuera de servicio y fuera de disponibilidad | maintenance_reports (`blocks_room`), rooms |
| RF-43 | Seguimiento y cierre de reportes | maintenance_reports |
| RF-44 | Confirmación por correo | email_notifications |
| RF-45 | Recordatorio un día antes | email_notifications, hotel_settings (`timezone`) |
| RF-46 | Aviso de cambio o cancelación | email_notifications |
| RF-47 | Push y avisos internos al personal | staff_notifications, push_subscriptions |
| RF-48 | Reporte de ocupación | reservation_room_nights, rooms, room_types, locations |
| RF-49 | Reporte de ingresos por método | payments, payment_lines, cash_shifts |
| RF-50 | Reporte de cancelaciones y no-shows | reservation_status_history, reservations |
| RF-51 | Reporte de anticipos pendientes | v_reservation_account, reservations |
| RF-52 | Exportar reportes a PDF | Sin tabla: lo genera la API |