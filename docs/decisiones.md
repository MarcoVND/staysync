# Registro de decisiones de diseño

Decisiones que ya se tomaron y que el código da por hechas. Léelo antes de cambiar una regla: si una historia nueva la contradice, acuérdalo con el responsable y actualiza esta entrada.

Cada entrada dice la decisión, la razón, de dónde sale (historia y PR; las reglas también están junto al código) y, si se descartó algo, la alternativa. Cuando tomes una decisión nueva en tu historia, escríbela en la sección «Decisiones» del PR y agrégala aquí.

Índice: [Limpieza](#limpieza-y-mantenimiento) · [Reservaciones y estancia](#reservaciones-y-estancia) · [Tiempo real y plataforma](#tiempo-real-y-plataforma) · [Pruebas](#pruebas) · [Ramas y despliegue](#ramas-y-despliegue) · [Dependencias y puntos de extensión pendientes](#dependencias-y-puntos-de-extensión-pendientes)

## Limpieza y mantenimiento

### No se reasigna una tarea `in_progress`
- **Decisión:** solo se asignan las tareas `pending` y se reasignan las `assigned`. Una tarea en limpieza, terminada o cancelada responde 409 `cleaning_task_not_assignable`.
- **Razón:** el empleado ya empezó a limpiar (`started_at`); cambiar de persona dejaría el trabajo y las horas a nombre de otra.
- **Origen:** HU-25, PR #145. Regla en `domain/cleaning/assignment.py` (`ASSIGNABLE_STATUSES`).
- **Alternativa descartada:** permitir reasignar en cualquier momento. Recepción espera a que la tarea termine.

### Asignar al mismo empleado no hace nada
- **Decisión:** volver a asignar la tarea a quien ya la tiene responde 200 sin cambios: no crea notificación, ni auditoría, ni evento.
- **Razón:** evita avisos y registros duplicados por un doble clic o dos pantallas.
- **Origen:** HU-25, PR #145. `is_already_assigned_to` en `domain/cleaning/assignment.py`.

### 404 para tareas ajenas o de otra locación
- **Decisión:** la tarea de otra locación (al tomar), la de otro empleado (al iniciar, terminar o consultar el detalle), la de otro hotel y la que no existe responden igual: 404.
- **Razón:** nadie puede deducir qué tareas existen ni quién las tiene. Un empleado sin locación no puede tomar nada.
- **Origen:** HU-26 (PR #147) y HU-27 (PR #148). `ensure_task_can_be_taken` y `ensure_task_belongs_to`.
- **Alternativa descartada:** 403, porque revelaría que el recurso existe.

### Tomar una tarea deja `assigned_by` vacío
- **Decisión:** cuando el empleado toma una habitación pendiente, la tarea queda `assigned` con `assigned_by` en `NULL`; la pantalla de recepción lo muestra como «La tomó el empleado». Si alguien la tomó o se la asignaron antes, 409 `task_taken`.
- **Origen:** HU-26, PR #147.

### «Mis tareas» y «Pendientes» son solo del rol de limpieza
- **Decisión:** `/limpieza/pendientes`, `/limpieza/mis-tareas` y las acciones de tomar, iniciar y terminar solo las usa el rol de limpieza (`require_housekeeping_staff`); el gerente y la recepcionista reciben 403 aunque tengan el módulo `housekeeping`. En el frontend, `ROLE_ONLY_PATHS`.
- **Razón:** trabajan con las tareas y la locación propias del empleado; el front desk reparte el trabajo desde `/limpieza`.
- **Origen:** HU-26, PR #147 (corrección `3f99f04`).

### Limpieza ve el tablero de habitaciones solo de su locación
- **Decisión:** `GET /api/habitaciones/estado` está abierto a los tres roles (módulo `rooms`), pero el personal de limpieza solo ve su locación. Pedir otra devuelve vacío y un empleado sin locación no ve nada.
- **Razón:** la misma regla que sus eventos en tiempo real (falla cerrado).
- **Origen:** HU-24, PR #143. `scoped_filters` en `domain/room_board/board.py`.

### Las fotos se sirven con `Cache-Control: private, no-store` y las ven los tres roles
- **Decisión:** no existe URL pública. `GET /api/mantenimiento/reportes/{id}/foto` responde `image/jpeg` con `Cache-Control: private, no-store` y `X-Content-Type-Options: nosniff`; 404 si el reporte no existe, es de otro hotel o no tiene foto. Gerente, recepcionista y limpieza pueden verla (módulo `housekeeping`).
- **Razón:** la foto se pide con el token de la sesión; `no-store` evita que quede en la caché del navegador de un celular compartido. Limpieza reporta y el gerente y la recepción dan seguimiento.
- **Origen:** TEC-12, PR #150. `api/routers/maintenance.py`.

### La foto se procesa antes de guardarse
- **Decisión:** se detecta el tipo por el contenido (solo JPEG, PNG y HEIC, hasta 10 MB y 50 MP), se aplica la orientación EXIF, se **eliminan todos los metadatos** (incluido el GPS) y se guarda un JPEG de máximo 1600 px en `hotels/{hotel_id}/maintenance/{uuid}.jpg`.
- **Origen:** TEC-12, PR #150.

### Al terminar una limpieza, la habitación queda «Fuera de servicio» si hay un reporte bloqueante
- **Decisión:** al terminar, la habitación pasa a `available`, salvo que tenga un reporte de mantenimiento abierto con `blocks_room`: entonces queda `out_of_service` y la respuesta lo dice en `room_status`.
- **Razón:** no se puede volver a rentar una habitación con una falla que impide usarla.
- **Origen:** HU-27, PR #148.

### Una habitación bloqueada no vuelve a la disponibilidad mientras se limpia
- **Decisión:** al iniciar la limpieza de una habitación con un reporte abierto que la bloquea, sigue «Fuera de servicio» en lugar de pasar a «En limpieza».
- **Razón:** «En limpieza» no bloquea la disponibilidad, así que la habitación se volvería a ofrecer hasta terminar la limpieza.
- **Origen:** HU-28 (ajusta HU-27). `room_status_while_cleaning` en `domain/cleaning/progress.py`. Iniciar y terminar bloquean también la fila de la habitación, el mismo candado que usan los reportes.

### Al cerrar un reporte, la habitación recupera su estado real
- **Decisión:** si ningún otro reporte abierto la bloquea, la habitación queda «Ocupada» si hay un huésped en estancia, «En limpieza» o «Sucia» según su tarea abierta, y «Disponible» en los demás casos. Un reporte que no bloqueaba no cambia nada.
- **Razón:** el issue dice «vuelve a Disponible», pero así se rentaría una habitación sucia u ocupada solo porque se arregló la falla.
- **Origen:** HU-28. `room_status_after_repair` en `domain/maintenance/reports.py`.
- **Caso sin cubrir:** si el huésped hace check-out mientras la habitación está fuera de servicio, [no se abre tarea de limpieza](#las-habitaciones-fuera-de-servicio-no-se-ensucian-en-el-check-out), así que al cerrar el reporte queda «Disponible» sin haberse limpiado.

### Quién reporta y quién da seguimiento a una falla
- **Decisión:** los tres roles reportan (limpieza solo en su locación; otra responde 404). La lista y el detalle son de `front_desk`; pasar a «En proceso» y cerrar pide `configuration`, que solo tiene el gerente. Un reporte abierto se puede cerrar sin pasar por «En proceso», siempre con notas.
- **Aviso:** se notifica a los gerentes activos, menos al que reporta.
- **Origen:** HU-28. La foto conserva su ruta de TEC-12, `GET /api/mantenimiento/reportes/{id}/foto`, no la del issue.

### La foto de un reporte se borra si la transacción no se confirma
- **Decisión:** la foto se guarda antes del insert y queda «en espera» (`StagedMaintenancePhotos`) hasta el commit; lo que no se confirmó se borra al terminar la petición.
- **Razón:** el archivo y la base no comparten transacción. Cubre también un commit que falla, y un error posterior al commit nunca borra la foto de un reporte guardado.
- **Origen:** HU-28. `get_staged_maintenance_photos` en `api/dependencies.py`.

## Reservaciones y estancia

### Las habitaciones fuera de servicio no se ensucian en el check-out
- **Decisión:** al hacer check-out, solo las habitaciones que no están `out_of_service` pasan a `dirty` y reciben una tarea de limpieza.
- **Razón:** una habitación fuera de servicio no debe volver al flujo de limpieza ni reaparecer como sucia.
- **Origen:** HU-20, PR #137. `infrastructure/database/check_out_repository.py`.

### Un saldo a favor también bloquea el check-out
- **Decisión:** el check-out exige saldo exactamente $0. Un saldo negativo (a favor del huésped) responde igual que uno pendiente: 409 `balance_due`.
- **Razón:** hay que devolver o aplicar ese dinero antes de cerrar la cuenta.
- **Origen:** HU-20, PR #137. `ensure_can_check_out` (`balance_due != 0`).

### Se puede agregar un cargo de monto 0 (cortesía)
- **Decisión:** el monto unitario de un cargo extra debe ser obligatorio y no negativo, pero **0 es válido**. La cantidad sí debe ser mayor que 0.
- **Razón:** permite registrar una cortesía en la cuenta sin que sume al saldo.
- **Origen:** HU-19, PR #136. El cuerpo del PR no lo menciona; está en `validated_new_charge` (`domain/reservations/charges.py`) y en `test_a_free_charge_requires_an_amount_and_zero_is_allowed`.

### La persona extra se registra como el cargo `additional_person`
- **Decisión:** al hacer check-in, las personas por encima de la capacidad incluida se cobran como el cargo del catálogo con `system_code = "additional_person"`, por habitación y noches. Superar la capacidad máxima es 422; bajar el número de personas no reembolsa.
- **Razón:** el cobro queda en la cuenta como cualquier otro cargo y `v_reservation_account` ya lo suma, sin migración.
- **Origen:** HU-18, PR #134. `ADDITIONAL_PERSON_SYSTEM_CODE` en `domain/extra_charges/extra_charge.py`. Un cargo del sistema se puede renombrar pero no desactivar (HU-11).

### El check-in exige el saldo cubierto y habitaciones en servicio
- **Decisión:** 409 `balance_due` si lo pagado no cubre lo requerido y 409 `room_out_of_service` si alguna habitación está fuera de servicio. La cotización (`/checkin/cotizar`) lo indica sin guardar nada.
- **Origen:** HU-18, PR #134.

### Una habitación queda bloqueada por cualquier `reservation_rooms` sin `released_at`
- **Decisión:** la disponibilidad trata como ocupada una habitación con cualquier fila activa de `reservation_rooms` (`released_at IS NULL`) en esas noches, igual que la restricción de exclusión de la base. Rango de consulta: de 1 a 92 noches.
- **Origen:** HU-12, PR #119.

### Los correos al huésped guardan una copia de los datos al encolarse
- **Decisión:** `GuestNotifier` encola solo si el huésped tiene correo y guarda un snapshot de los datos, para que la confirmación refleje lo que se confirmó aunque la reservación cambie después. Se encola en la misma transacción: si se revierte, no queda correo.
- **Origen:** HU-29, PR #124.

### «Hoy» es el día en la zona horaria del hotel
- **Decisión:** el panel del día, «terminadas hoy» de limpieza y los vencimientos usan `hotel_settings.timezone`, no UTC ni la zona del servidor. Cada lista del panel tiene un tope de 200 elementos.
- **Origen:** HU-45 (PR #141) y HU-25 (PR #145).

## Tiempo real y plataforma

### El segundo factor del panel se pide con un token temporal, antes de abrir la sesión
- **Decisión:** con la contraseña correcta, la API responde un token de 5 minutos (para escribir el código) o de 15 (para configurar el segundo factor). Ninguno abre el panel: la sesión se crea solo con un código válido. Un super admin sin segundo factor no puede trabajar, ni con una sesión abierta.
- **Razón:** estas cuentas alcanzan a todos los hoteles; una contraseña robada no debe bastar.
- **Origen:** HU-34 y HU-36.

### Los intentos de código se cuentan por miembro, y cada código sirve una vez
- **Decisión:** máximo 5 códigos por ventana y por miembro, sin importar la IP, y cada intento se cuenta **antes** de revisarlo. `platform_users.totp_last_timecode` guarda el último intervalo aceptado y rechaza ese código o uno anterior.
- **Razón:** un código tiene solo 6 dígitos. Cambiar de IP o enviar peticiones simultáneas no debe dar más intentos, y un código visto por otra persona no debe servirle.
- **Origen:** HU-36.

### El secreto TOTP se cifra con una llave propia que se puede rotar
- **Decisión:** `STAYSYNC_TOTP_ENCRYPTION_KEY` (Fernet) es obligatoria para arrancar la API. Acepta varias llaves separadas por comas: la primera cifra y todas descifran.
- **Consecuencia:** si se pierde la llave, nadie del equipo puede usar su segundo factor. El rescate es `staysync-create-super-admin --force`, que crea otro super admin para restablecer a los demás.
- **Origen:** HU-36.

### El aviso de inactividad del panel nunca renueva la sesión por su cuenta
- **Decisión:** un minuto antes de los 30 de inactividad aparece un aviso. Solo «Seguir conectado» renueva; al vencer, se cierra. Las pestañas comparten en `localStorage` la hora de la última petición (solo la hora).
- **Razón:** si cada pestaña renovara «por si acaso», dos pestañas olvidadas mantendrían la sesión abierta sin fin.
- **Consecuencia:** una petición periódica en segundo plano del panel contaría como actividad; no la agregues sin resolver esto.
- **Origen:** HU-34.

### La bitácora de la plataforma tiene su propio módulo
- **Decisión:** `platform_audit` (solo `super_admin`) es el permiso de `/admin/bitacora`, aparte de `platform_team`.
- **Origen:** HU-34; lo usará HU-43.

### El panel lee a los gerentes de un hotel entrando a su contexto solo para esa consulta
- **Decisión:** `GET /api/plataforma/hoteles/{id}` fija `app.hotel_id` para leer `users` y lo vacía en cuanto termina, dentro de la misma transacción. La lista y la edición de hoteles nunca fijan un hotel: usan `hotels_platform_select` y `hotels_platform_update`.
- **Razón:** el resto de la petición no debe ver datos de un hotel por accidente; de los gerentes solo se expone si ya definieron su contraseña, nunca el hash.
- **Origen:** HU-39.

### El historial de un hotel muestra sus 50 movimientos más recientes
- **Decisión:** el detalle trae las 50 entradas más nuevas de `platform_audit_logs` del hotel, sin paginación. La bitácora completa, con filtros, es la de HU-43 (`/admin/bitacora`).
- **Origen:** HU-39.

### Editar el nombre y el contacto de un hotel es del super admin
- **Decisión:** `PATCH /api/plataforma/hoteles/{id}` usa el módulo `hotel_lifecycle` (solo super admin); soporte solo consulta. El identificador (`slug`) no se acepta en la edición.
- **Origen:** HU-39.

### Las invitaciones a gerentes desde el panel comparten el alta de HU-38
- **Decisión:** `ManagerOnboarding` (`application/platform_hotels/manager_onboarding.py`) agrega al gerente sin contraseña, emite su enlace, encola el correo y registra `user_created` en la bitácora del hotel con el miembro de StaySync como autor. Lo usan el alta de hotel (HU-38) y la invitación de otro gerente (HU-41). El reenvío reutiliza `AccountSetupInvitation`, que invalida los enlaces anteriores.
- **Consecuencia:** reenviar pide el módulo `manager_invitations` (soporte y super admin); invitar a otro gerente pide `hotel_lifecycle` (solo super admin). Un hotel cancelado no recibe gerentes nuevos ni reenvíos (409 `hotel_cancelled`); uno suspendido sí, para dejarlo listo antes de reactivarlo. Nadie del equipo ve ni define contraseñas.
- **Origen:** HU-41.

### Suspender o cancelar un hotel solo cambia su estado
- **Decisión:** las acciones de HU-40 cambian `hotels.status` y escriben en la bitácora de plataforma; no tocan sesiones, usuarios ni datos. El efecto sale de lo que ya existía: cada petición revisa el estado del hotel (TEC-04), el refresh lo rechaza, el flujo de eventos en tiempo real termina cuando vence el token de acceso (15 minutos como máximo) y no se puede reconectar, y las tareas programadas y el envío de correos solo recorren `jobs_active_hotels()` (TEC-10).
- **Consecuencia:** reactivar devuelve el acceso con las mismas cuentas y sesiones que no hayan vencido. Reactivar deja el hotel en `active`, aunque antes estuviera en prueba. Cancelar es definitivo y pide escribir el identificador.
- **Motivo:** obligatorio para suspender y cancelar, opcional para reactivar.
- **Origen:** HU-40.

### El alta de un hotel se hace entera o no se hace
- **Decisión:** `POST /api/plataforma/hoteles` hace todo en la transacción de la petición con `staysync_platform`: `provision_hotel()`, estado inicial y contacto, contexto del hotel nuevo, gerente sin contraseña, token de alta y correo en la cola. Antes revisa el identificador y el correo; si alguno ya existe (o pierde la carrera contra el índice único), responde 409 `slug_unavailable` o `email_unavailable` con el campo en `details` y no queda nada.
- **Bitácoras:** `hotel_created` y `manager_invited` en `platform_audit_logs`; en `audit_logs` del hotel, `user_created` con el miembro de StaySync como autor (`platform_user_id`).
- **Consecuencia:** el resumen previo de la pantalla muestra las políticas y los cargos por defecto desde constantes del frontend (`new-hotel-schema.ts`); si cambian los valores por defecto de `hotel_settings` o de `provision_hotel()`, hay que cambiarlas también (la prueba de integración del alta revisa los de la base).
- **Origen:** HU-38.

### La pantalla para activar una cuenta del panel llegó con HU-34
- **Decisión:** `/admin/activar-cuenta` y `POST /api/plataforma/auth/password/reset`, previstos en HU-35, se adelantaron. Comparten la pantalla con la app de los hoteles (`SetPasswordScreen`).
- **Razón:** sin ellos, el primer super admin que crea la consola no podría definir su contraseña.
- **Origen:** HU-34.

### Los eventos se publican dentro de la transacción y se entregan al hacer commit
- **Decisión:** el caso de uso devuelve los eventos y el router los publica con `pg_notify` en la transacción de la petición. Cada evento lleva `location_ids`; sin ellos no llega al personal de limpieza (falla cerrado). `cleaning.tasks_created` se renombró `cleaning_task.changed`.
- **Razón:** una pantalla nunca se entera de un cambio que no ocurrió ni se pierde uno que sí.
- **Origen:** TEC-13, PR #142; `location_ids` en el check-out, PR #147.

### El canal SSE usa `fetch` con streaming, no `EventSource`
- **Decisión:** el cliente lee `GET /api/eventos` con `fetch` y un parser SSE propio. El stream termina cuando vence el token (15 min) y el cliente reconecta con el nuevo.
- **Razón:** `EventSource` no envía encabezados y el token no debe ir en la URL (quedaría en los registros del proxy).
- **Origen:** TEC-13, PR #142.

### Sin canal, las pantallas consultan cada 30 s
- **Decisión:** `useFallbackPolling` consulta cada 30 s solo mientras el canal está caído; al volver, se vuelve a consultar todo. Sin internet, los botones que guardan se deshabilitan de forma central desde `Button`.
- **Origen:** TEC-13, PR #142.

### El push sale del proceso de la API, después del commit
- **Decisión:** `BackgroundPushNotifier` lanza el envío en segundo plano cuando la transacción se confirma; con rollback no sale nada. Se reintenta una vez ante 429, 5xx o falla de red, y nunca hace fallar la operación. `staff_notifications.push_sent_at` se llena si salió a al menos un dispositivo; una suscripción que responde 404 o 410 se borra.
- **Razón:** llega de inmediato y no pide otro servicio. Si la API se apaga justo en ese momento el push se pierde, pero el aviso interno ya está guardado.
- **Origen:** TEC-09. `infrastructure/push/background_push_notifier.py` y `application/push/deliver_push.py`.
- **Alternativa descartada:** una cola con su worker, como la de los correos: tardaría lo que dure cada pasada.

### Solo se aceptan suscripciones de servicios push conocidos
- **Decisión:** el `endpoint` debe ser `https` y de Google, Mozilla, Apple o Microsoft; cualquier otro responde 422. Un navegador con otro servicio se agrega en `domain/push/subscriptions.py`.
- **Razón:** el servidor hace peticiones a esa dirección: sin la lista, un usuario podría dirigirlas a la red interna (SSRF).
- **Origen:** TEC-09.

### Un dispositivo recibe los avisos del último usuario que entró en él
- **Decisión:** registrar un dispositivo que era de otro usuario del mismo hotel lo pasa al actual. Si era de otro hotel, 409 `push_subscription_taken` y el frontend crea una suscripción nueva. Al cerrar sesión se borra en la API y en el navegador, con un límite de 3 s que nunca impide salir.
- **Razón:** los celulares se comparten entre turnos. Si la sesión vence sin cerrarla, el dispositivo sigue recibiendo avisos: así llegan durante todo el turno.
- **Origen:** TEC-09.

### Sin claves VAPID no hay push, y todo lo demás funciona
- **Decisión:** las tres `STAYSYNC_VAPID_*` van juntas o ninguna (con una parte, la API no arranca). Sin ellas el aviso solo se escribe en el log, `GET /api/push/clave-publica` responde `null` y la tarjeta dice que no está disponible.
- **Origen:** TEC-09.

## Pruebas

### Las pruebas de rendimiento van aparte y en serie
- **Decisión:** la suite corre en paralelo con `pytest -n auto -m "not perf"` (una base por worker) y las pruebas con presupuesto de tiempo, marcadas `perf`, corren después en serie. En el CI son dos pasos.
- **Razón:** con la CPU saturada por los workers, esos tiempos dejan de ser confiables. Con ello, la suite pasó de unos 40 min a unos 17 a 23 min.
- **Origen:** PR #135. Si una prueba `perf` falla solo por tiempo con la máquina cargada, se repite; no se sube el límite sin acordarlo (PR #145: pasó al tercer intento).

## Ramas y despliegue

### Promoción por fast-forward: develop → testing automática, testing → main manual
- **Decisión:** solo `develop` recibe PRs. Cuando su CI pasa, el workflow `Promoción` adelanta `testing` al commit probado; `main` (producción) se adelanta a `testing` a mano (Actions → `Promoción` → *Run workflow*) con la aprobación del responsable en el environment `production`. Las dos promociones son fast-forward, nunca merge commits.
- **Razón:** `testing` y `main` apuntan siempre a commits que ya pasaron el CI en `develop`, y nada llega a producción sin revisarlo antes en `testing`.
- **Protección (rulesets):** `develop` acepta solo PRs con `backend` y `frontend` en verde y una aprobación (el admin puede integrar sus PRs sin aprobación, nunca con push directo); `testing` y `main` solo las actualiza la GitHub App `staysync-promoter`. Ninguna se puede borrar ni recibir force push.
- **Origen:** PR #152. El workflow se lee desde `main`: un cambio a `promote.yml` funciona hasta que llega a `main`.
- **Alternativa descartada:** promover `main` automáticamente (cada historia llegaría directo a producción y `testing` no serviría para revisar) y usar `GITHUB_TOKEN` (no puede saltarse un ruleset).

### El CI descarga PostgreSQL del espejo de Google
- **Decisión:** el servicio `postgres` del job `backend` usa `mirror.gcr.io/library/postgres:16-alpine`.
- **Motivo:** Docker Hub limitaba las descargas y después `public.ecr.aws` respondió «Data limit exceeded» varias veces seguidas, lo que tumbaba el job en 16 segundos sin correr pruebas. El espejo de Google es público, no pide cuenta y sirve la misma imagen oficial.
- **Consecuencia:** si el espejo fallara, la alternativa es volver a `public.ecr.aws/docker/library/postgres:16-alpine`. Solo cambia de dónde se descarga, no la versión.

### El CI corre solo con push, nunca por pull request
- **Decisión:** `ci.yml` se dispara con cada push a cualquier rama salvo `testing`, y no con `pull_request`. Un PR muestra los checks del último push de su rama (el mismo commit), y con eso cumple el ruleset de `develop`.
- **Razón:** antes, cada push a una rama con PR abierto corría el CI dos veces (push y pull request), y el job del backend tarda más de 10 minutos. `testing` se omite porque solo recibe commits que ya pasaron el CI en `develop`.
- **Consecuencia:** un PR desde un fork no tendría checks (su push ocurre en otro repositorio); habría que integrarlo con `--admin` después de revisarlo.
- **Origen:** pedido del responsable, 30 de diciembre de 2026.

## Dependencias y puntos de extensión pendientes

Lo que ya dejó preparado el código para las historias que faltan. Los demás detalles de cada historia están en su issue (`gh issue view N`).

### Mapa de dependencias y reparto del trabajo

Actualizado el 28 de diciembre de 2026, con HU-28 ya integrada. Quién tiene cada issue está en su asignación de GitHub (`gh issue list --assignee @me`).

```
FASE 6
  TEC-09 push ──► HU-46 notificaciones (tarjeta «Activar notificaciones» y push)
       └────────► TEC-14 PWA (comparten el mismo service worker)

FASE 7 (no depende de la 6 ni de la 8)
  HU-30 recordatorio por correo       independiente (correos TEC-08 y tareas TEC-10 ya existen)
  HU-31 ocupación ──► HU-32 ingresos  comparten la página /reportes y el PDF con WeasyPrint
  HU-33 bitácora del hotel            independiente; los «Accesos de soporte» aparecen con HU-42

FASE 8 (una cadena)
  HU-34 login del panel ◄──► HU-36 segundo factor   (base de toda la fase)
     ├─► Equipo y cuenta:  HU-35 recuperar contraseña ──► HU-37 equipo
     │                     HU-43 bitácora de plataforma
     └─► Hoteles:          HU-39 lista y detalle ──► HU-38 alta ──► HU-41 gerentes
                                              ├──► HU-40 cambiar estado
                                              └──► HU-42 modo soporte

FASE 9
  TEC-14  PWA después de TEC-09; despliegue y respaldos requieren acceso a Dokploy y S3
```

| Orden | MarcoVND (base del panel y hoteles) | FranciscoJavi3r (notificaciones, correos, bitácoras, equipo y reportes) |
| --- | --- | --- |
| 1 | HU-34 + HU-36 (#80, #82) | TEC-09 (#41) |
| 2 | HU-39 (#85) | HU-46 (#93) |
| 3 | HU-38 (#84) | HU-30 (#76) |
| 4 | HU-40 (#86) | HU-33 (#79) |
| 5 | HU-41 (#87) | HU-35 (#81), cuando HU-34 esté en `develop` |
| 6 | HU-42 (#88) | HU-37 (#83) |
| 7 | TEC-14: despliegue, Traefik y respaldos (#46) | HU-43 (#89) |
| 8 | | HU-31 y después HU-32 (#77, #78) |
| 9 | | TEC-14: PWA, manifest y caché del service worker (#46) |

**Reglas para trabajar en paralelo**
- **HU-34 y HU-36 son el camino crítico**: bloquean nueve historias de la fase 8. Las hace una sola persona, porque HU-34 obliga al super admin a configurar el segundo factor antes de continuar.
- **HU-31 y HU-32 van con la misma persona y en orden**: comparten la página, el generador de PDF y las librerías del sistema de WeasyPrint en el Dockerfile.
- **HU-42 va al final de la fase 8**: oculta acciones y rechaza escrituras (403 `read_only`) en toda la app del hotel, así que choca con cualquier otro cambio de pantallas.
- **HU-30 no espera a HU-40**: el estado del hotel ya existe, así que desde ahora omite a los hoteles suspendidos o cancelados.
- **HU-35, HU-37 y HU-43 reutilizan** el layout del panel, la sesión de plataforma y la escritura en `platform_audit_logs` de HU-34. Se empiezan cuando HU-34 esté integrada en `develop`.
- **Nombres de auditoría compartidos**: `support_access` y `support_access_end` (HU-42 los escribe y HU-33 los muestra).
- **Migraciones**: los ids son secuenciales (`0011_…`). Si dos ramas crean una migración a la vez chocan en el número y en `down_revision`: antes del push, actualiza tu rama desde `develop` y renumera si hace falta.
- **Archivos de conflicto frecuente**: `api/dependencies.py`, `app/router.tsx`, `app/layouts/menu-config.ts`, `backend/tests/fixtures/role-access.json` y `domain/realtime/events.py`. PRs pequeños y actualizar desde `develop` seguido.
- **Revisión cruzada**: cada quien aprueba los PRs del otro.

### Fase 6 · Limpieza y mantenimiento

**HU-46 · Notificaciones del usuario** (issue #93)
- **La tarjeta para activar el push ya existe** (TEC-09): monta `PushNotificationsCard` (`shared/push`) en `/notificaciones`; hoy está en «Mi cuenta». En iPhone solo dice, en una línea, que hay que agregar la app a la pantalla de inicio: la guía completa es de esta historia.
- **Lee `staff_notifications`** solo del usuario de la sesión, de la más reciente a la más antigua y con paginación (`GET /api/notificaciones`, marcar una o todas como leídas). Las filas ya se escriben desde HU-25, HU-26 y HU-28 (`maintenance_reported` lleva `room_id`, no el id del reporte).
- **Emite `notification.created`**: el evento ya existe en el backend (`RealtimeEvent.notification_created`) y en el frontend (`REALTIME_EVENT_TYPES`), pero nadie lo emite y `QUERY_KEYS_BY_EVENT['notification.created']` está vacío (`shared/realtime/query-invalidation.ts`). Hay que emitirlo al crear la notificación (con el `location_ids` de los destinatarios) y llenar esa entrada con la clave de la campana y de la lista.
- La campana de la barra superior hoy usa `unreadNotificationCount` de `ShellDataContext` (`app/layouts/shell-data.ts`) con valor por defecto 0, y `/notificaciones` es un placeholder.

### Fases siguientes

- **Fase 7 · Correos, reportes y bitácora** (HU-30 a HU-33). HU-30: recordatorio por correo un día antes, con una tarea por hotel del planificador (TEC-10) y la cola de correos (TEC-08), en la zona horaria del hotel. HU-31 y HU-32: reportes de ocupación e ingresos para el gerente (módulo `reports`, hoy `/reportes` es un placeholder). HU-33: consulta de la bitácora de auditoría (`/config/bitacora`, solo lectura), incluidos los accesos del soporte.
- **Fase 8 · Panel de StaySync** (HU-34 a HU-43). Aplicación para el equipo de StaySync, con API bajo `/api/plataforma/...`: inicio de sesión, recuperación de contraseña y segundo factor, equipo, alta y estado de hoteles y modo de solo lectura de soporte. Ya existen la base (tablas `platform_*`, rol `staysync_platform`, `PLATFORM_ROLE_ACCESS`, la sesión, el login y el segundo factor, y el layout con sus permisos, de HU-34 y HU-36). El soporte entra por `get_hotel_scope`, marcado como punto de extensión para `TokenType.SUPPORT_ACCESS`. `/admin/hoteles`, `/admin/equipo` y `/admin/bitacora` son placeholders (`features/platform/platform-placeholders.tsx`) que reemplazan HU-39, HU-37 y HU-43. HU-35 agrega «¿Olvidaste tu contraseña?» y el correo de contraseña cambiada: la pantalla que define la contraseña ya existe. HU-37 agrega el botón que restablece el segundo factor de otro miembro: su endpoint ya existe.
- **Fase 9 · Producción** (TEC-14): despliegue y respaldos sin pasos manuales.
